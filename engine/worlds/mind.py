"""The thinking. Somebody comes with a page and a question, and gets a thought or a Trouble.

    m = Mind(settings)
    m.start()
    m.people(["sharda", "raju"])
    thought = m.think("sharda", "sharda-000012", system, user, shape)

The way of a question: it waits for its turn, today's limit is checked, OpenClaw asks in that person's name, and the
meter hands the question to the AI. While the AI is gone one person tries for all, and the others hear at once that it
is no use yet.
"""

from base64 import b64encode
from collections import deque
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
import http.client
import itertools
import json
import os
from pathlib import Path
import select
import statistics
import threading
import time
import uuid

import yaml

from . import log, speak
from .brain import GATEWAY, METER, NOBODY, Brain
from .meter import Call, Day, Meter, PORT
from .speak import Question, Trouble, ms

LANES = {"ollama": 1, "key": 4, "claude": 2}  # how many think at the same time
PATIENCE = {"ollama": 300, "key": 120, "claude": 240}  # seconds for one thought
HEAD_START = 600  # seconds an urgent question goes ahead. Not for ever, or the quiet ones would never have a turn
FIRST_WAIT, LONGEST_WAIT = 5, 60  # seconds until somebody tries again when the AI is gone
TELL_AGAIN = 20  # and never tell anybody to come back later than this: the watcher may have repaired it by then
SLOW = 45  # seconds. Five people who think that long look up every four minutes at best
GOING = 5  # seconds an Ollama may take to let its model go
AFTERWARDS = 10  # seconds OpenClaw may take to tidy up once the answer is there
SHOWN = "One line in the terminal changes that, and the page shows it."
HOLDS = ("gone", "sign_in", "busy")  # what concerns everybody, and not only this one thought

__all__ = ["Mind", "Thought", "Trouble"]


@dataclass(frozen=True)
class Thought:
    text: str  # as the AI wrote it
    tokens_in: int
    tokens_out: int
    seconds: float  # without the time in the queue
    model: str
    cost: float | None  # in dollars, if the company says so itself


NOBODY_WAITS = "Nobody waits for this thought any more."


class Line:
    """Whose turn is it? Urgent ones first, then whoever waited longest. Nobody thinks two things at once."""

    def __init__(self, lanes: Callable[[], int]):
        self.lanes, self.moved = lanes, threading.Condition()
        self.waiting: list[tuple] = []
        self.thinking: set[str] = set()
        self.numbers = itertools.count()

    @contextmanager
    def turn(self, who: str, urgent: bool, wanted: Callable[[], bool] = lambda: True):
        """wanted: does anybody still wait for this thought? Whoever nobody waits for leaves the line."""
        ticket = (time.monotonic() - (HEAD_START if urgent else 0), next(self.numbers), who)
        with self.moved:
            self.waiting.append(ticket)
            try:
                while self._next() is not ticket:
                    self.moved.wait(1)
                    if not wanted():
                        raise Trouble("slow", NOBODY_WAITS)
                self.thinking.add(who)
            finally:
                self.waiting.remove(ticket)
                self.moved.notify_all()
        try:
            yield
        finally:
            with self.moved:
                self.thinking.discard(who)
                self.moved.notify_all()

    def _next(self) -> tuple | None:
        if len(self.thinking) >= self.lanes():
            return None
        return min((ticket for ticket in self.waiting if ticket[2] not in self.thinking), default=None)

    def look_again(self) -> None:
        with self.moved:
            self.moved.notify_all()


class Mind:
    """settings: settings.Settings. claw: the folder shared with OpenClaw. keep: a folder of our own.

    zone is a function that names the time zone in which a day ends. changed is called when the page has something new
    to show."""

    def __init__(
        self,
        settings,
        claw: Path | str = "/claw",
        keep: Path | str = "/world",
        *,
        changed: Callable[[], None] = lambda: None,
        zone: Callable[[], str] = lambda: "UTC",
        gateway: str | None = None,
        meter: str = METER,
        meter_port: int = PORT,
        companies: list[dict] | None = None,
        env: dict = os.environ,
    ):
        self.settings, self.claw, self.changed, self.zone, self.env = settings, Path(claw), changed, zone, env
        host, _, port = (gateway or env.get("AW_OPENCLAW") or f"openclaw:{GATEWAY}").rpartition(":")
        self.gateway = (host, int(port))
        self.brain = Brain(claw, keep, meter)
        self.day = Day(Path(keep) / "today.json", lambda: self.zone())
        self.meter = Meter(self._whose, self._count, port=meter_port)
        known = _known()
        self.companies = {company["id"]: company for company in companies or known["companies"]}
        self.old = {model["name"]: model["old"] for model in known["local"] if "old" in model}
        self.line = Line(lambda: LANES.get(self._kind(), 1))
        self.names: list[str] = []
        self.known: set[str] = set()  # whom OpenClaw already knows
        self.voices: dict[tuple, object] = {}
        self.recent: deque[float] = deque(maxlen=9)
        self.held: Trouble | None = None  # why nobody can think right now
        self.signed_out = False  # whether that was because of Claude Code's sign-in
        self.resting = False  # the world is stopped, so nobody needs the model in the memory
        self.fails, self.trying, self.asked_claude, self.chosen = 0, False, 0.0, self._choice()
        self.lock, self.over = threading.RLock(), threading.Event()

    # == beginning and end ==

    def start(self) -> None:
        self.meter.start()
        self._write()
        self.settings.changed(self._settings_changed)
        self._ask_about_claude()

    def stop(self) -> None:
        self.over.set()
        self.line.look_again()
        self._let_go()
        self.meter.stop()

    def rest(self, on: bool = True) -> None:
        """The world was stopped, or goes on. A local model leaves the memory of the computer for so long."""
        self.resting = on
        if on and not self.line.thinking:
            threading.Thread(target=self._let_go, name="let-go", daemon=True).start()

    def _let_go(self) -> None:
        ai = self.settings.ai
        if ai and ai["kind"] == "ollama" and self.recent:
            self._voice(ai).let_go(ai["model"])

    def people(self, names: list[str]) -> None:
        """Who lives here. OpenClaw notices by itself, nothing has to be started again."""
        with self.lock:
            self.names = list(dict.fromkeys(names))
            self._write()

    def _write(self) -> None:
        with self.lock:
            if self.brain.write(self.names, claude=self._kind() == "claude"):
                self.known.clear()

    def _settings_changed(self) -> None:
        with self.lock:
            before, self.chosen = self.chosen, self._choice()
            new = self.chosen != before
            if new:
                self.held, self.fails = None, 0
                self.recent.clear()
        self._write()
        if new:
            self._ask_about_claude()
            if (ai := before[0]) and ai["kind"] == "ollama":  # the memory is for the next one
                voice = self._voice(ai)
                threading.Thread(target=voice.let_go, args=(ai["model"],), name="let-go", daemon=True).start()
        self.line.look_again()

    def _choice(self) -> tuple:
        ai = self.settings.ai
        return ai, self.settings.key(ai["provider"]) if ai and ai["kind"] == "key" else None

    # == thinking ==

    def away(self) -> Trouble | None:
        """Why nobody can think, if that's known without asking the AI: there is none, no key, or no sign-in."""
        ai = self.settings.ai
        if not ai:
            return Trouble("gone", "No AI is chosen yet.", ms(TELL_AGAIN))
        try:
            self._key(ai)
            if ai["kind"] == "claude":
                self._is_signed_in()
        except Trouble as trouble:
            return trouble
        return None

    def think(self, who: str, look: str, system: str, user: str, shape: dict | None, urgent: bool = False) -> Thought:
        """Blocks until the thought is there. Safe from every thread. Raises Trouble."""
        return self._think(who, look, system, user, shape, urgent)

    def try_out(
        self,
        system: str,
        user: str,
        shape: dict | None,
        wait: float = 900,
        wanted: Callable[[], bool] = lambda: True,
    ) -> Thought:
        """One question the whole way, in nobody's name. Waits so many seconds for OpenClaw to be there, and is broken off
        as soon as nobody wants the answer any more."""
        until = time.monotonic() + wait
        while not self._is_ready():
            if self.over.is_set() or time.monotonic() > until:
                raise self._starting()
            self.over.wait(1)
        return self._think(
            self._nobody(),
            f"trial-{uuid.uuid4().hex[:8]}",
            system,
            user,
            shape,
            urgent=True,
            anyway=True,
            wanted=wanted,
        )

    def _think(self, who, look, system, user, shape, urgent, anyway=False, wanted=lambda: True) -> Thought:
        self._may(scout=False, anyway=anyway)  # no use to stand in line for a no
        with self.line.turn(who, urgent, wanted):
            ai, scout = self._may(scout=True, anyway=anyway)
            try:
                thought = self._ask(ai, who, look, Question(system, user, shape, ai["model"], self._key(ai)), wanted)
            except Trouble as trouble:
                self._went_wrong(ai, trouble)
                raise self._soon(trouble) from None
            finally:
                if scout:
                    self.trying = False
            self._went_well(ai, thought)
            self._make_room(ai)
        if self.resting:  # the last answer came after the world was stopped
            self.rest()
        return thought

    def _make_room(self, ai: dict) -> None:
        """An Ollama piles up old pages until its model goes. So it goes in between, while nobody else thinks."""
        if ai["kind"] != "ollama" or self.over.is_set():
            return
        voice, people = self._voice(ai), len(self.names) + 1  # and whoever tries it out in the setup
        if voice.is_full(ai["model"], people):
            voice.let_go(ai["model"], wait=GOING)

    def _may(self, scout: bool, anyway: bool) -> tuple[dict, bool]:
        """(the AI, does this one try for all). Raises the reason when nobody can think now."""
        with self.lock:
            if self.over.is_set():
                raise Trouble("gone", "The world is closing.")
            ai = self.settings.ai
            if not ai:
                raise Trouble("gone", "No AI is chosen yet.", ms(TELL_AGAIN))
            if full := self.day.full(
                ai["kind"], self.settings.limits, underway=len(self.line.thinking) - 1 if scout else 0
            ):
                raise full
            self._signed_in_again()
            if self.held and not anyway and (self.trying or ms() < self.held.again_at):
                raise self._soon(Trouble(self.held.kind, self.held.words, max(self.held.again_at, ms(2))))
            tries = bool(self.held) and scout
            self.trying = self.trying or tries
            return ai, tries

    def _went_wrong(self, ai: dict, trouble: Trouble) -> None:
        if trouble.kind not in HOLDS or self.over.is_set() or ai != self.settings.ai:
            return
        with self.lock:
            news = not self.held or self.held.words != trouble.words
            self.fails += 1
            wait = min(FIRST_WAIT * 2 ** min(self.fails - 1, 10), LONGEST_WAIT)
            self.held = Trouble(trouble.kind, trouble.words, trouble.again_at or ms(wait))
            self.signed_out = ai["kind"] == "claude" and self._claude_state() != "signed_in"
        if ai["kind"] == "claude" and trouble.kind == "sign_in":
            self._ask_about_claude()
        if news:
            log(f"Nobody can think right now: {trouble.words}")
            self.changed()

    def _signed_in_again(self) -> None:
        """Nobody has to wait once the watcher has signed in, in the terminal."""
        if self.held and self.signed_out and self._claude_state() == "signed_in":
            self.held, self.fails, self.signed_out = None, 0, False

    def _went_well(self, ai: dict, thought: Thought) -> None:
        with self.lock:
            back, self.held, self.fails = self.held, None, 0
            if ai == self.settings.ai:
                self.recent.append(thought.seconds)
        if back:
            log("They can think again")
        self.changed()

    @staticmethod
    def _soon(trouble: Trouble) -> Trouble:
        """The same trouble, with a time to come back that isn't too far away. Only a limit lasts until midnight."""
        if trouble.kind in HOLDS:
            return Trouble(trouble.kind, trouble.words, min(trouble.again_at or ms(FIRST_WAIT), ms(TELL_AGAIN)))
        return trouble

    # == one question ==

    def _ask(self, ai: dict, who: str, look: str, question: Question, wanted=lambda: True) -> Thought:
        if ai["kind"] == "claude":
            self._is_signed_in()
        self._introduce(who)
        call = Call(who, look, question, ai["kind"], None if ai["kind"] == "claude" else self._voice(ai))
        self.meter.expect(call)
        began = time.monotonic()
        try:
            said = self._through_openclaw(call, began + PATIENCE[ai["kind"]], wanted)
        finally:
            self.meter.forget(call)
        seconds = round(time.monotonic() - began, 2)
        if call.voice is None:
            self._take_from_claude(call, said)
        if call.trouble:
            if call.trouble.kind == "fault":
                self.known.clear()  # look again if OpenClaw is there with all that belongs to it
            raise call.trouble
        if not call.complete:
            raise self._starting() if _not_ready(said) else Trouble("fault", _openclaw_says(said))
        return Thought(call.text, call.tokens_in, call.tokens_out, seconds, ai["model"], call.cost)

    def _through_openclaw(self, call: Call, until: float, wanted=lambda: True) -> dict | None:
        """What OpenClaw answers, or None when it was the meter that knew first how this ends."""
        packed = b64encode(json.dumps({"system": call.question.system, "user": call.question.user}).encode()).decode()
        body = {"model": f"openclaw/{call.who}", "messages": [{"role": "user", "content": f"look:{packed}:look"}]}
        # A session for this one question. The word in its name keeps it off the disk.
        session = f"agent:{call.who}:dashboard:incognito-{uuid.uuid4()}"
        link = http.client.HTTPConnection(*self.gateway, timeout=10)
        try:
            headers = self._headers() | {"x-openclaw-session-key": session}
            link.request("POST", "/v1/chat/completions", json.dumps(body), headers)
            complete = None
            while not select.select([link.sock], [], [], 0.2)[0]:
                now = time.monotonic()
                complete = complete or (now if call.complete else None)
                if self.over.is_set():
                    call.fail(Trouble("gone", "The world is closing."))
                elif now > until:
                    call.fail(self._too_slow(call))
                elif not self._still_asked(call):  # nobody waits for the slow one after choosing a quick one
                    call.fail(Trouble("busy", "Another AI was chosen in the middle of this thought."))
                elif not wanted():
                    call.fail(Trouble("slow", NOBODY_WAITS))
                if call.trouble or complete and now - complete > AFTERWARDS:
                    return None
            reply = link.getresponse()
            said = json.loads(reply.read(8 << 20))
            return said | {"status": reply.status} if isinstance(said, dict) else {"status": reply.status}
        except (OSError, http.client.HTTPException, ValueError):
            if call.taken:  # the AI is thinking already, and that is paid for
                self._wait_for(call, until)
            else:
                self.known.clear()
                call.fail(self._starting())
            return None
        finally:
            link.close()  # with this OpenClaw stops as well

    def _wait_for(self, call: Call, until: float) -> None:
        while not (call.complete or call.trouble or self.over.wait(0.2)):
            if time.monotonic() > until:
                call.fail(self._too_slow(call))
        call.fail(Trouble("gone", "The world is closing."))  # changes nothing when it came to an end by itself

    def _still_asked(self, call: Call) -> bool:
        ai = self.settings.ai
        return bool(ai) and (ai["kind"], ai["model"]) == (call.kind, call.question.model)

    @staticmethod
    def _too_slow(call: Call) -> Trouble:
        if call.kind != "claude" and not call.taken:
            return Trouble("gone", "OpenClaw is still busy with starting and didn't pass the question on.")
        name = "Claude Code" if call.kind == "claude" else call.question.model
        return Trouble("slow", f"{name} didn't come to an end in {PATIENCE[call.kind]} seconds.")

    def _take_from_claude(self, call: Call, said: dict | None) -> None:
        """Claude Code answers OpenClaw directly, so its answer and its count come back with the reply."""
        used = (said or {}).get("usage") or {}
        call.tokens_in, call.tokens_out = used.get("prompt_tokens") or 0, used.get("completion_tokens") or 0
        if call.trouble and call.trouble.kind == "slow":  # broken off, so nobody says what it took
            call.tokens_in = speak.guess(call.question.system + call.question.user)
        if call.tokens_in or call.tokens_out:
            self._count(call)
        if not said or call.trouble or _not_ready(said):
            return
        choice = (said.get("choices") or [{}])[0]
        text = (choice.get("message") or {}).get("content") or ""
        if said["status"] == 200 and text and choice.get("finish_reason") == "stop":
            call.text = text
            call.finish()
        else:
            call.fail(_claude_says(_openclaw_says(said)))

    def _introduce(self, who: str) -> None:
        """Makes sure OpenClaw knows this one. It takes a moment after somebody moved in."""
        with self.lock:
            if who not in (self._nobody(), *self.names):
                self.names.append(who)
                self._write()
        until, needed = time.monotonic() + 20, {who, self._nobody()}
        while not needed <= self.known:
            answer = self._get("/v1/models") if self._is_ready() else None
            if answer is None:
                raise self._starting()
            self.known = {str(row.get("id", "")).removeprefix("openclaw/") for row in answer.get("data") or []}
            if not needed <= self.known:
                if time.monotonic() > until or self.over.wait(0.5):
                    raise Trouble("gone", "OpenClaw is still getting to know everybody.", ms(3))

    # == OpenClaw ==

    def _headers(self) -> dict:
        return {"authorization": f"Bearer {self.brain.secret('gateway')}", "content-type": "application/json"}

    def _get(self, path: str) -> dict | None:
        link = http.client.HTTPConnection(*self.gateway, timeout=5)
        try:
            link.request("GET", path, headers=self._headers())
            reply = link.getresponse()
            answer = json.loads(reply.read(1 << 20))
            return answer if reply.status == 200 and isinstance(answer, dict) else None
        except (OSError, http.client.HTTPException, ValueError):
            return None
        finally:
            link.close()

    def _is_ready(self) -> bool:
        """Our plugin answers this one, and it is the last to come. Without it no question gets through whole."""
        return self._get("/only-their-words") is not None

    def _starting(self) -> Trouble:
        words = "OpenClaw is still starting. The very first time it has to be fetched, the terminal shows how far it is."
        if self.names:  # somebody lives here, so it was there before
            words = "OpenClaw isn't ready. It needs up to a minute to start. If it takes longer, stop the world in " \
                    "the terminal and start it again."
        return Trouble("gone", words, ms(3))

    # == the AI ==

    def _kind(self) -> str:
        return (self.settings.ai or {}).get("kind", "ollama")

    def _key(self, ai: dict) -> str | None:
        if ai["kind"] != "key":
            return None
        key = self.settings.key(ai["provider"])
        if not key:
            raise Trouble(
                "sign_in", f"There is no key for {self.companies[ai['provider']]['name']}. Put one in, in the setup."
            )
        return key

    def _voice(self, ai: dict):
        """Kept, because a voice remembers what a model doesn't know."""
        which = (ai["kind"], ai.get("provider") or self.settings.ollama)
        if which not in self.voices:
            self.voices[which] = (
                speak.Ollama(self.settings.ollama, self.old)
                if ai["kind"] == "ollama"
                else speak.voice(self.companies[ai["provider"]])
            )
        return self.voices[which]

    def _nobody(self) -> str:
        return NOBODY[self._kind() == "claude"]

    def _whose(self, secret: str) -> str | None:
        return self.brain.whose(secret, [self._nobody(), *self.names])

    def _count(self, call: Call) -> None:
        self.day.count(call.kind, call.tokens_in + call.tokens_out, call.cost)

    @property
    def narrow(self) -> bool:
        """Does this AI need a short page, with only the few steps that make sense most? Small local ones do."""
        ai = self.settings.ai
        if not ai or ai["kind"] != "ollama":
            return False
        return self._voice(ai).is_small(ai["model"])

    # == what the page shows ==

    @property
    def seconds(self) -> float | None:
        """The middle of the last thoughts. One that took ages doesn't move it."""
        with self.lock:
            return round(statistics.median(self.recent), 1) if self.recent else None

    def ai(self) -> dict:
        """Picture.ai in types.ts."""
        ai, seconds = self.settings.ai, self.seconds
        if not ai:
            return {
                "words": "no AI yet",
                "state": "gone",
                "trouble": "Choose an AI in the setup.",
                "seconds": None,
                "today": self.day.today("ollama"),
            }
        words = {"ollama": f"{ai['model']} on this computer", "claude": "your own Claude Code"}.get(ai["kind"])
        words = words or f"{ai['model']} from {self.companies[ai['provider']]['name']}"
        self._signed_in_again()
        trouble = self.held or self.away() or self.day.full(ai["kind"], self.settings.limits)
        if trouble:
            state = "slow" if trouble.kind == "busy" else "gone"
        else:
            state = "slow" if (seconds or 0) > SLOW else "fine"
        return {
            "words": words,
            "state": state,
            "seconds": seconds,
            "today": self.day.today(ai["kind"]),
            **({"trouble": trouble.words} if trouble else {}),
        }

    def claude(self) -> dict:
        """Setup.claude in types.ts."""
        command = f"{self.env.get('AW_COMMAND') or 'worlds'} claude"
        if self.env.get("AW_CLAUDE") != "on":
            return {
                "state": "off",
                "command": command,
                "words": "OpenClaw has no way out to the internet so far, and Claude Code needs one. "
                "This line opens it, gets Anthropic's own program and starts Anthropic's own sign-in.",
            }
        state = self._claude_state()
        if state != "signed_in" and time.monotonic() - self.asked_claude > 20:
            self._ask_about_claude()
        if state == "signed_in":
            return {"state": state, "command": command}
        if state is None:
            return {"state": "starting", "command": command, "words": "Looking if Claude Code is there."}
        missing = (
            "Claude Code isn't here yet." if state == "missing" else "Claude Code is here, but nobody is signed in."
        )
        return {"state": "signed_out", "command": command, "words": missing}

    def _is_signed_in(self) -> None:
        state = self.claude()
        if state["state"] == "off":
            raise Trouble("sign_in", "OpenClaw has no way to the internet yet, and Claude Code needs one. " + SHOWN)
        if state["state"] == "signed_out":
            raise Trouble("sign_in", f"{state['words']} {SHOWN}")

    def _claude_state(self) -> str | None:
        try:
            return json.loads((self.claw / "claude.json").read_text())["state"]
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _ask_about_claude(self) -> None:
        """OpenClaw's container looks for this file and answers with claude.json: signed_in, signed_out or missing."""
        if self.env.get("AW_CLAUDE") != "on":
            return
        self.asked_claude = time.monotonic()
        try:
            (self.claw / "claude.ask").touch(0o600)
        except OSError:
            pass


def _known() -> dict:
    return yaml.safe_load(Path(__file__).with_name("models.yaml").read_text(encoding="utf-8"))


def _not_ready(said: dict | None) -> bool:
    """OpenClaw's own no, before it asked anybody. A no from Claude Code can have the same status."""
    error = (said or {}).get("error")
    error = error if isinstance(error, dict) else {}
    return said is not None and (
        said["status"] == 401
        and error.get("type") != "authentication_error"
        or error.get("code") == "agent_database_starting"
        or "Unknown model: p-" in str(error.get("message"))
    )


def _openclaw_says(said: dict | None) -> str:
    error = (said or {}).get("error")
    words = str(error.get("message") or "") if isinstance(error, dict) else ""
    return f"OpenClaw couldn't finish the thought{': ' + words[:200] if words else '.'}"


def _claude_says(words: str) -> Trouble:
    """OpenClaw hands on what Claude Code printed, so the words have to be enough."""
    low = words.lower()
    if any(sign in low for sign in ("login", "log in", "logged in", "authenticat", "oauth", "401", "api key")):
        return Trouble("sign_in", f"Claude Code isn't signed in. {SHOWN}")
    if "extra usage" in low or "usage credits" in low:
        return Trouble(
            "sign_in",
            "Anthropic counts this as extra usage, and your account has none left or has it switched off. "
            "You find it on claude.ai under Settings, Usage.",
        )
    if any(sign in low for sign in ("limit", "429", "quota")):
        return Trouble("busy", "Your Claude plan has reached its limit for now.", ms(15 * 60))
    if any(sign in low for sign in ("overloaded", "529", "500", "503")):
        return Trouble("busy", "Anthropic is overloaded right now.", ms(30))
    if "memory is too low" in low:
        return Trouble("busy", "There isn't enough memory left on this computer for Claude Code.", ms(60))
    return Trouble("fault", words)
