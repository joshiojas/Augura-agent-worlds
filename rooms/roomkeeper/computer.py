"""The one small computer. One person at a time sits down at it.

For each command the room is copied to /home/<name> in memory, the command runs there as that person's own Linux user,
everything it started is ended, and what is there then is copied back. So nobody's program ever touches the disk on
which the rooms are, nobody else's things are anywhere near while it runs, and whatever it does to its own home can't
outgrow the memory set aside for it.

The server is root with two rights only: it may become another user and another group. It has no right to read what
isn't its own, to give files away or to end other users' programs. It does those things by being the person for a
moment (`Person.acting`).
"""

import contextlib
import ctypes
import os
import platform
import re
import select
import signal
import subprocess
import time
from dataclasses import dataclass

from .folders import Folder, Limits, No, copy

HOME = "/home"
SHARED = ("/tmp", "/dev/shm", "/dev/mqueue")  # everywhere else a person could leave something
USERS = "/run"  # /etc/passwd and /etc/group are links to here
PEOPLE = range(20_000, 60_000)  # their numbers as Linux users

PROGRAMS = 64  # at once
OPEN_FILES, MEMORY = 256, 512 * 1024**2  # for each program
FIRST, LAST = 700, 1100  # letters of the output that are kept from its beginning and its end
PRINTED_MAX = 20 * 1024**2  # nobody reads that, so it's a program that can't stop
MEMORY_PART = 0.8  # of the container's memory, when a command is ended
SHARED_FILES = 10_000  # sweeping them up would take too long
TICK = 0.02  # seconds between two looks at all this

LIMITS = "nice -n 19 choom -n 1000 -- prlimit".split() + [
    f"--nproc={PROGRAMS}",
    f"--nofile={OPEN_FILES}",
    f"--as={MEMORY}",
    "--core=0",
]
PLAIN = {
    "PATH": "/usr/local/bin:/usr/bin:/bin",
    "LANG": "C.UTF-8",
    "TERM": "dumb",
    "SHELL": "/bin/bash",
    "TMPDIR": "/tmp",
    "PYTHONDONTWRITEBYTECODE": "1",
    "PYTHONUNBUFFERED": "1",
    "PIP_NO_INDEX": "1",  # it would try for a minute
    "PIP_DISABLE_PIP_VERSION_CHECK": "1",
}
NO_INTERNET = re.compile(
    r"resolve host|name resolution|name or service not known|network is unreachable|unknown host"
    r"|nodename nor servname|temporary failure resolving|from versions: none",
    re.I,
)
CLOCK = "/usr/local/lib/world-clock.so"  # lets a program see the world's time instead of the real one

libc = ctypes.CDLL(None, use_errno=True)
# setresuid and setresgid straight from the kernel. The ones in the C library would change every thread of this program.
SET_USER, SET_GROUP = {"x86_64": (117, 119), "aarch64": (147, 149)}.get(platform.machine(), (None, None))


class Broken(Exception):
    """This computer can't be trusted any more. A new start of the container makes it whole."""


def call(number, *numbers):
    if libc.syscall(ctypes.c_long(number), *map(ctypes.c_long, numbers)) == -1:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))


# == People ==


@dataclass(frozen=True)
class Person:
    name: str
    number: int

    @property
    def home(self):
        return f"{HOME}/{self.name}"

    @contextlib.contextmanager
    def acting(self):
        """Is this person for a while, in this thread only."""
        call(SET_GROUP, -1, self.number, -1)
        try:
            call(SET_USER, -1, self.number, -1)
            try:
                yield
            finally:
                call(SET_USER, -1, 0, -1)
        finally:
            call(SET_GROUP, -1, 0, -1)

    def end_programs(self):
        """Ends everything this person has running and returns how many programs there were.

        The system ends them all in one go, and a program that is about to start another one doesn't get to it. Looking
        for them one by one would miss those that start themselves again all the time.
        """
        there_were = len(self.running())
        for attempt in range(500):
            with self.acting(), contextlib.suppress(ProcessLookupError):
                os.kill(-1, signal.SIGKILL)
            reap()
            if not self.running():
                return there_were
            time.sleep(min(0.001 * attempt, 0.02))
        raise Broken("a program can't be ended")

    def running(self):
        return [pid for pid, number, state in programs() if number == self.number and state not in "ZX"]

    def forget_shared_memory(self):
        """Old ways for programs to share memory outlive the programs. Only their owner may take them away."""
        for kind, forget in (
            ("shm", lambda number: libc.shmctl(number, 0, None)),
            ("msg", lambda number: libc.msgctl(number, 0, None)),
            ("sem", lambda number: libc.semctl(number, 0, 0)),
        ):
            with self.acting():
                for number in shared_memory(kind):
                    forget(number)


def programs():
    """(number, number of the user, state) of every program there is."""
    for pid in filter(str.isdigit, os.listdir("/proc")):
        with contextlib.suppress(OSError):
            with open(f"/proc/{pid}/status", encoding="utf-8", errors="replace") as file:
                facts = dict(line.split(":", 1) for line in file if line.startswith(("State:", "Uid:")))
            yield int(pid), int(facts["Uid"].split()[0]), facts["State"].split()[0]


def reap():
    with contextlib.suppress(ChildProcessError):
        while os.waitpid(-1, os.WNOHANG)[0]:
            pass


def shared_memory(kind):
    with contextlib.suppress(FileNotFoundError), open(f"/proc/sysvipc/{kind}") as file:
        return [int(line.split()[1]) for line in list(file)[1:]]
    return []


# == The computer ==


@dataclass
class Ran:
    out: str
    code: int
    cut: bool
    seconds: float


class Computer:
    def __init__(self, limits=None):
        self.limits = limits or space(HOME)

    def run(self, person, room, command, seconds, keep, wanted, ahead=0, zone="UTC"):
        """Runs a command in a copy of a room. `keep` gets the opened copy and returns the paths of what couldn't be
        kept. `wanted` is a file that can be read from as soon as nobody waits for the answer. Then nothing is
        kept."""
        self.check_clean()
        try:
            self._get_ready(person, room)
            ran, notes, dropped = self._command(person, command, seconds, wanted, ahead, zone)
            if dropped:
                return None
            with _home(person) as home:
                left = keep(home)
            if left:
                names = [ascii(path)[1:-1][:80] for path in left[:5]] + [f"and {len(left) - 5} more"] * (len(left) > 5)
                notes.append(
                    f"Not kept, because the room is full or it isn't a plain file with a plain name: {', '.join(names)}"
                )
            ran.out = "\n".join([part for part in (ran.out.rstrip("\n"), *(f"[{note}]" for note in notes)) if part])
            return ran
        finally:
            self._sweep(person)

    def _get_ready(self, person, room):
        write_users(person)
        os.chmod(HOME, 0o1777)  # only for the moment in which the person makes their own home
        try:
            with person.acting():
                os.mkdir(person.home, 0o700)
        finally:
            os.chmod(HOME, 0o755)
        with Folder(person.home, person.acting) as home:
            if copy(room, home, self.limits):
                raise No("Your room holds more than your computer can. Something has to go before it starts.")

    def _command(self, person, command, seconds, wanted, ahead, zone):
        """(what came out, what is to be told about it, whether nobody waits any more)"""
        started, memory_before = time.monotonic(), ended_for_memory()
        child = subprocess.Popen(
            [*LIMITS, f"--fsize={self.limits.size}", "env", "-C", person.home, "bash", "-c", command],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            cwd="/",
            env=surroundings(person, ahead, zone),
            user=person.number,
            group=person.number,
            extra_groups=[],
            umask=0o077,
            start_new_session=True,
        )
        printed = Printed(child.stdout.fileno())
        with child.stdout:
            why = self._watch(child, printed, wanted, started + seconds)
            code = child.poll()
            left_running = person.end_programs()
            child.wait(5)
            for _ in range(64):  # what was still on its way
                if not printed.take():
                    break
        if code is None:
            code = 124
        if ended_for_memory() > memory_before:
            why = "memory"
        out, cut = printed.text()
        notes = {
            "time": [f"Stopped after {seconds} seconds."],
            "printed": ["Stopped, because it printed without end."],
            "memory": ["Stopped, because it needed more memory than this computer has."],
            "files": ["Stopped, because it made more files than this computer can hold."],
        }.get(why, [])
        if why == "ended" and left_running:
            notes.append("What it had left running was closed. Nothing goes on here when a command ends.")
        if NO_INTERNET.search(out):
            notes.append("This computer has no internet. What is on it is all there is.")
        ran = Ran(out, code if code >= 0 else 128 - code, cut, round(time.monotonic() - started, 3))
        return ran, notes, why == "dropped"

    def _watch(self, child, printed, wanted, until):
        """Waits for the end of a command, or for a reason to end it. Returns which one it was."""
        with _opened(os.pidfd_open(child.pid)) as ended:
            waiting = [ended, wanted, printed.fd]
            while True:
                left = until - time.monotonic()
                ready = select.select(waiting, [], [], min(max(left, 0), TICK))[0]
                if printed.fd in ready and not printed.take():
                    waiting.remove(printed.fd)  # everybody closed it. The command may still go on
                if ended in ready:
                    return "ended"
                if wanted in ready:
                    return "dropped"
                if left <= 0:
                    return "time"
                if printed.size > PRINTED_MAX:
                    return "printed"
                if memory_used() > MEMORY_PART:
                    return "memory"
                if sum(map(files_in, SHARED)) > SHARED_FILES:
                    return "files"

    def _sweep(self, person):
        """Nothing of a person stays outside their room. If that can't be made sure, nobody may use this computer any
        more."""
        try:
            person.end_programs()
            person.forget_shared_memory()
            for path in filter(os.path.isdir, SHARED):
                with Folder(path, person.acting) as folder:
                    folder.empty()
            if os.path.isdir(person.home):
                with _home(person) as home:
                    home.empty()
                os.rmdir(person.home)
        except OSError as error:
            raise Broken(f"it couldn't be cleaned: {error}") from error
        self.check_clean()

    def check_clean(self):
        for path in filter(os.path.isdir, (HOME, *SHARED)):
            if os.listdir(path):
                raise Broken(f"something is left in {path}")
        if any(map(shared_memory, ("shm", "msg", "sem"))):
            raise Broken("some shared memory is left")
        if any(number in PEOPLE for _, number, state in programs() if state not in "ZX"):
            raise Broken("a program is still running")


def _home(person):
    """The person's home, opened. They may have locked themselves out of it."""
    with person.acting():
        os.chmod(person.home, 0o700)
    return Folder(person.home, person.acting)


@contextlib.contextmanager
def _opened(fd):
    try:
        yield fd
    finally:
        os.close(fd)


def space(path):
    """What fits into the part of the memory that is set aside for a home. A room can hold just as much, so whatever
    fits there can be kept, and a full home shows itself as a full disk always does. The home itself and what it lies
    in count as files too."""
    disk, most = os.statvfs(path), Limits()
    return Limits(min(disk.f_blocks * disk.f_frsize, most.size), min(disk.f_files - 2, most.things))


def files_in(path):
    """How many files there are on the disk that begins at a path, without looking at them."""
    with contextlib.suppress(FileNotFoundError):
        disk = os.statvfs(path)
        return disk.f_files - disk.f_ffree
    return 0


def write_users(*people):
    """Who there is on this computer: root, and whoever sits at it now."""
    known = [("root", 0, "/"), *((person.name, person.number, person.home) for person in people)]
    for name, lines in (
        ("passwd", [f"{name}:x:{number}:{number}:{name}:{home}:/bin/bash\n" for name, number, home in known]),
        ("group", [f"{name}:x:{number}:\n" for name, number, _ in known]),
    ):
        with open(f"{USERS}/{name}", "w") as file:
            file.writelines(lines)
            os.fchmod(file.fileno(), 0o644)


def surroundings(person, ahead, zone):
    """The variables a command finds. `ahead` is how many seconds the world's clock is ahead of the real one."""
    around = {**PLAIN, "HOME": person.home, "USER": person.name, "LOGNAME": person.name, "TZ": zone}
    if abs(ahead) >= 2 and os.path.exists(CLOCK):
        around |= {"LD_PRELOAD": CLOCK, "WORLD_AHEAD": str(int(ahead))}
    return around


def zone(name):
    """A time zone this computer knows, or UTC."""
    known = re.fullmatch(r"[A-Za-z0-9_+-]+(/[A-Za-z0-9_+-]+){0,2}", name) and os.path.isfile(
        f"/usr/share/zoneinfo/{name}"
    )
    return name if known else "UTC"


# == What a command printed ==


class Printed:
    """Keeps the beginning and the end of what comes out of a pipe, and lets the rest go."""

    def __init__(self, fd):
        self.fd, self.size, self.head, self.tail = fd, 0, bytearray(), bytearray()
        os.set_blocking(fd, False)

    def take(self):
        """Whether there can be more."""
        try:
            data = os.read(self.fd, 65536)
        except BlockingIOError:
            return True
        self.size += len(data)
        room = max(4 * FIRST - len(self.head), 0)
        self.head += data[:room]
        self.tail = (self.tail + data[room:])[-4 * LAST :]
        return bool(data)

    def text(self):
        """(the text, whether something was left out)"""
        if len(self.head) + len(self.tail) == self.size:
            text = plain(self.head + self.tail)
            if len(text) <= FIRST + LAST:
                return text, False
            head = tail = text
        else:
            head, tail = plain(self.head), plain(self.tail)
        head, tail = head[:FIRST], tail[-LAST:]
        head = head[: head.rfind("\n", FIRST // 2) + 1] or head  # whole lines, where there are lines
        tail = tail[tail.find("\n", 0, LAST // 2) + 1 :]
        return (
            f"{head.rstrip()}\n[... a part in the middle was left out, {self.size:,} letters were printed ...]\n{tail}",
            True,
        )


CODES = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)?|[@-_])")


def plain(data):
    """Text without colours, bells and other codes for a screen. Lines that say the same again and again are counted
    instead."""
    text = CODES.sub("", data.decode("utf-8", "replace")).replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
    text = "".join(letter for letter in text if letter in "\n\t\u200d" or letter.isprintable())
    text = re.sub(r"\n{4,}", "\n\n\n", text)
    return SAME_LINES.sub(lambda same: f"{same[1]}[the same line {same[0].count(chr(10)) - 1:,} more times]\n", text)


SAME_LINES = re.compile(r"^(.+\n)\1{4,}", re.M)


# == Memory ==

CGROUPS = "/sys/fs/cgroup"


def memory_used():
    """How much of the container's memory is taken, from 0 to 1, without what the system could forget at once. 0 if
    there is no limit."""
    with contextlib.suppress(OSError, ValueError, KeyError):
        if os.path.exists(f"{CGROUPS}/memory.stat"):
            base, now, most, cached = CGROUPS, "memory.current", "memory.max", "file"
        else:
            base, now, most, cached = f"{CGROUPS}/memory", "memory.usage_in_bytes", "memory.limit_in_bytes", "cache"
        facts = _facts(f"{base}/memory.stat")
        used, limit = (_number(f"{base}/{name}") for name in (now, most))
        return (used - facts[cached] + facts["shmem"]) / limit if limit < 2**60 else 0
    return 0


def ended_for_memory():
    """How many programs the system itself had to end so far, because there was no memory left."""
    for path in (f"{CGROUPS}/memory.events", f"{CGROUPS}/memory/memory.oom_control"):
        with contextlib.suppress(OSError, KeyError, ValueError):
            return _facts(path)["oom_kill"]
    return 0


def _facts(path):
    with open(path) as file:
        return {name: int(value) for name, value, *_ in map(str.split, file) if value.isdigit()}


def _number(path):
    with open(path) as file:
        return int(file.read())
