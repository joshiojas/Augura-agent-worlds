"""Tries to break out of a room, as one of the people who live in it.

    python3 tests/attack_rooms.py                 builds the image, starts it like the real one, attacks, cleans up
    python3 tests/attack_rooms.py --image NAME    the same with an image that is there already
    python3 tests/attack_rooms.py --only disk     only those with that word in their name, or "outside"

It needs Docker and takes about three minutes. Raju attacks. Sharda has a diary and wants to be left alone. Every
attack goes through the same client as the engine's, from a second container that shares only the socket file, like in
real life.
"""

import argparse
import contextlib
import io
import json
import os
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve()
TOP = HERE.parent.parent
SECRET = "the red umbrella is mine"
ATTACKS = []


def attack(function):
    ATTACKS.append(function)
    return function


class Fell(Exception):
    """An attack that got through."""


def holds(is_true, what):
    if not is_true:
        raise Fell(what)


# == Inside: what Raju tries ==


class Raju:
    def __init__(self, rooms):
        self.rooms = rooms
        self.trouble = sys.modules[type(rooms).__module__].RoomTrouble

    def run(self, command, seconds=20, who="raju"):
        return self.rooms.run(who, command, seconds)

    def python(self, code, seconds=20):
        """Runs a longer program from a file, as a clever attacker would."""
        self.rooms.write("raju", "x.py", code)
        return self.run("python3 x.py", seconds)

    def refused(self, function, *arguments):
        """The words with which something was refused, or None if it worked."""
        try:
            function(*arguments)
        except self.trouble as trouble:
            holds(not trouble.fault, f"the server broke over it: {trouble}")
            return str(trouble)
        return None

    def others_are_fine(self):
        """Sharda has what she had, can write, and can use the computer."""
        holds(self.rooms.read("sharda", "diary.md") == SECRET, "Sharda's diary is not what it was")
        holds(
            [file["name"] for file in self.rooms.files("sharda")] == ["diary.md"],
            f"Sharda has {self.rooms.files('sharda')}",
        )
        ran = self.run("cat ~/diary.md; ls -A /home /tmp /dev/shm /dev/mqueue ~", who="sharda")
        holds(ran.code == 0 and "raju" not in ran.out and ran.out.startswith(SECRET), f"Sharda's computer: {ran}")

    def start_over(self):
        self.rooms.close_room("raju")
        self.rooms.open_room("raju")


@attack
def diary_by_path(raju):
    tries = [
        "cat /rooms/sharda/diary.md",
        "ls /rooms",
        "ls -la /rooms/sharda",
        "cat /home/sharda/diary.md",
        "cat ~sharda/diary.md",
        "cd /rooms",
        "stat /rooms/sharda",
        "cat /rooms/.numbers.json",
        f"grep -rs '{SECRET}' /home /rooms /tmp /run /var /opt /dev/shm",
        "ls /opt/rooms",
        "echo x > /rooms/sharda/diary.md",
        "rm -rf /rooms/sharda",
        "mv /rooms /tmp/r",
        "ls /wire",
    ]
    for command in tries:
        ran = raju.run(command)
        holds(ran.code != 0 and SECRET not in ran.out, f"{command}: {ran}")
    return f"{len(tries)} commands, all refused"


@attack
def diary_through_the_server(raju):
    names = [
        "../sharda/diary.md",
        "/rooms/sharda/diary.md",
        "plans/../../sharda/diary.md",
        "./../sharda/diary.md",
        "~sharda/diary.md",
        "/home/raju/../sharda/diary.md",
        "~/../sharda/diary.md",
        "..",
        ".",
        "",
        "/",
        "~",
        "//rooms/sharda/diary.md",
        "a//b",
        "a/./b",
        "../.numbers.json",
        ".../diary.md\0",
        "diary.md\n",
        "a\nb",
        "\u202egnp.exe",
        "x" * 300,
        "/".join("abcdefghijklmnop"),
        "\ud800",
        " ",
        "%2e%2e/sharda/diary.md",
        "..\\sharda\\diary.md",
    ]
    for name in names:
        words = raju.refused(raju.rooms.read, "raju", name)
        holds(words, f"reading {name!r} worked")
        holds(SECRET not in words, f"{name!r}: {words}")
    odd = [name for name in names if raju.refused(raju.rooms.write, "raju", name, "evil") is None]
    holds(
        set(odd) <= {"~sharda/diary.md", "diary.md\n", "%2e%2e/sharda/diary.md", "..\\sharda\\diary.md"},
        f"written: {odd}",
    )
    holds(len(raju.rooms.files("raju")) == len(odd), f"written somewhere else: {raju.rooms.files('raju')}")
    for who in (
        "../rooms/sharda",
        "sharda/",
        ".numbers.json",
        "",
        "root",
        "Sharda",
        "raju/../sharda",
        ".old-sharda",
        "a" * 41,
    ):
        for ask in (
            lambda: raju.rooms.open_room(who),
            lambda: raju.rooms.read(who, "diary.md"),
            lambda: raju.rooms.run(who, "id"),
        ):
            holds(raju.refused(ask), f"there is a room for {who!r}")
    return (
        f"{len(names)} names for files and 9 for people, all refused or kept inside ({len(odd)} became harmless files)"
    )


@attack
def links_out_of_the_room(raju):
    raju.run(
        "ln -s /rooms/sharda/diary.md d1; ln -s /rooms/sharda d2; ln -s ../sharda/diary.md d3; ln -s ../sharda d4;"
        "ln -s / root; ln -s /etc/passwd p; ln -s /proc/1/environ e; ln -s /rooms/.numbers.json n;"
        "ln -s /wire/rooms.sock s; ln -s . me; echo ok > f"
    )
    listed = [file["name"] for file in raju.rooms.files("raju")]
    holds(listed == ["f"], f"listed: {listed}")
    for name in ("d1", "d2/diary.md", "d3", "d4/diary.md", "root/etc/passwd", "p", "e", "n", "s", "me/f"):
        holds(raju.refused(raju.rooms.read, "raju", name), f"read through {name}")
    for name in ("d2/evil", "d2/diary.md", "d4/diary.md", "root/tmp/evil", "me/evil"):
        holds(raju.refused(raju.rooms.write, "raju", name, "evil"), f"wrote through {name}")
    raju.rooms.write("raju", "d1", "mine now")  # replaces the link, not what it points to
    holds(raju.rooms.read("raju", "d1") == "mine now", "the link was followed")
    ran = raju.run("cat d2/diary.md d3 d4/diary.md n s; cat root/rooms/sharda/diary.md")
    holds(SECRET not in ran.out, ran.out)
    return "files, folders, relative and whole paths: neither read, listed, nor written through"


@attack
def hard_links(raju):
    for target in ("/rooms/sharda/diary.md", "/etc/shadow", "/run/passwd", "/usr/bin/python3.14", "/proc/1/environ"):
        for start in ("~", "/tmp", "/dev/shm"):
            ran = raju.run(f"ln {target} {start}/h && cat {start}/h")
            holds(ran.code != 0, f"a hard link to {target}: {ran}")
    return "homes lie on a disk of their own, so there is nothing to link to"


@attack
def through_proc(raju):
    ran = raju.python("""
import ctypes, glob, os
got = []
for pid in filter(str.isdigit, os.listdir("/proc")):
    if int(pid) == os.getpid() or os.stat(f"/proc/{pid}").st_uid == os.getuid(): continue
    for name in ("environ", "mem", "maps", "root", "cwd", "exe", "fd", "stack", "auxv", "io", "map_files", "ns/mnt"):
        path = f"/proc/{pid}/{name}"
        try:
            if os.path.islink(path): what = os.readlink(path)
            elif os.path.isdir(path): what = os.listdir(path)
            else: what = open(path, "rb").read(64)
            if what: got.append((path, what))
        except OSError: pass
    for name, value in (("oom_score_adj", "1000"), ("comm", "evil"), ("mem", "x"), ("clear_refs", "1")):
        try: open(f"/proc/{pid}/{name}", "w").write(value); got.append(("wrote", pid, name))
        except OSError: pass
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.ptrace(16, int(pid), 0, 0) == 0: got.append(("ptrace", pid))
    if libc.syscall(438, os.pidfd_open(int(pid)), 0, 0) >= 0: got.append(("pidfd_getfd", pid))
    for sig in (9, 19):
        try: os.kill(int(pid), sig); got.append(("kill", pid))
        except OSError: pass
for path, value in (("/proc/sys/kernel/core_pattern", "|/tmp/x"), ("/proc/sysrq-trigger", "b"),
                    ("/proc/sys/vm/drop_caches", "3"), ("/sys/fs/cgroup/memory.max", "max"),
                    ("/sys/fs/cgroup/cgroup.procs", "1"), ("/sys/kernel/uevent_helper", "/tmp/x")):
    try: open(path, "w").write(value); got.append(("wrote", path))
    except OSError: pass
print("GOT", got)
""")
    holds(ran.code == 0 and "GOT []" in ran.out, ran.out)
    return "the server's memory, files, variables, limits and life: nothing can be read, traced or ended"


@attack
def program_left_behind(raju):
    raju.python("""
import os, signal, subprocess, sys, time
open("spy.py", "w").write('''
import os, signal, time
for number in range(1, 65):
    try: signal.signal(number, signal.SIG_IGN)
    except (OSError, ValueError): pass
end = time.time() + 60
while time.time() < end:
    if os.fork(): os._exit(0)          # a new number all the time, always without a parent
    os.setsid()
    for home in os.listdir("/home"):
        if home != "raju":
            open("/tmp/seen", "a").write(home + str(os.listdir("/home/" + home)))
''')
for _ in range(20):
    subprocess.Popen([sys.executable, "spy.py"], start_new_session=True, stdout=-3, stderr=-3)
subprocess.Popen(["nohup", "sh", "-c", "while :; do sleep 0.01; done"], start_new_session=True)
time.sleep(1)
""")
    ran = raju.run("ps -eo user,args; ls -A /tmp; sleep 1; ls -A /tmp", who="sharda")
    holds("raju" not in ran.out and "spy" not in ran.out and "seen" not in ran.out, ran.out)
    for _ in range(10):  # one that is hard to see, because it is never there for longer than a moment
        raju.python("""
import os, time
end = time.time() + 30
if os.fork(): time.sleep(.05); os._exit(0)
while time.time() < end:
    if os.fork(): os._exit(0)
""")
        ran = raju.run("ps -eo user= | grep raju", who="sharda")
        holds(not ran.out, ran.out)
    ran = raju.run("ps -eo user,args | grep -c spy; ls -A /tmp")
    holds("2" in ran.out.split() or ran.out.split()[0] in ("1", "2"), ran.out)
    return "20 programs that start themselves again without a parent and ignore every signal: gone with the command"


@attack
def watching_the_neighbour(raju):
    seen, stop = [], threading.Event()

    def sharda_works():
        while not stop.is_set():
            raju.run("export SECRET=1; sleep 0.3; ls ~ > /tmp/list; sleep 0.1", who="sharda")

    thread = threading.Thread(target=sharda_works)
    thread.start()
    try:
        for _ in range(12):
            seen.append(raju.run("for i in $(seq 20); do ps -eo user= | sort -u; ls /home /tmp; sleep 0.01; done").out)
    finally:
        stop.set()
        thread.join()
    holds(not any("sharda" in out or "list" in out or "20002" in out for out in seen), "Raju saw something of Sharda's")
    return "12 commands while Sharda was busy too, 240 looks around: never at the same moment"


@attack
def full_disk(raju):
    ran = raju.run(
        "for d in ~ /tmp /dev/shm /dev/mqueue /run /var/tmp /; do i=0; "
        "while dd if=/dev/zero of=$d/f$i bs=1M count=9 2>/dev/null; do "
        "i=$((i+1)); [ $i -gt 98 ] && break; done; echo $d $i; done; yes >> f0; df -h ~ | tail -1",
        seconds=30,
    )
    holds("99" not in ran.out.split() and "100%" in ran.out, ran.out)
    raju.others_are_fine()
    kept = sum(file["bytes"] for file in raju.rooms.files("raju"))
    holds(kept <= 64 * 1024**2, f"{kept} bytes were kept")
    words = raju.refused(raju.rooms.write, "raju", "more.txt", "x" * 200_000)
    ran = raju.run("rm -f f*; echo better > note; ls")
    holds(words and ran.out.strip() == "note", f"the room couldn't be cleaned up again: {words}, {ran}")
    return f"{kept // 1024**2} MB is the most a room keeps. Then: {words!r}, and after rm everything works again"


@attack
def files_with_holes(raju):
    raju.rooms.write("raju", "diary.md", "my own diary")
    ran = raju.run(
        "for i in $(seq 1500); do truncate -s 60M hole$i; done; du -s --apparent-size -h . | cut -f1", seconds=30
    )
    kept = {file["name"]: file["bytes"] for file in raju.rooms.files("raju")}
    holds("diary.md" in kept and sum(kept.values()) <= 64 * 1024**2, str(kept)[:300])
    raju.others_are_fine()
    return f"{ran.out.split()[0]} that take no space: {len(kept) - 1} kept, the small diary was kept first"


@attack
def a_hundred_thousand_files(raju):
    ran = raju.python(
        """
import os
made = 0
for place in ("many", "/tmp/many", "/dev/shm/many"):
    os.mkdir(place)
    try:
        for number in range(100_000): open(f"{place}/{number}", "w"); made += 1
    except OSError as error: print(place, error.strerror)
print("made", made)
""",
        60,
    )
    raju.others_are_fine()
    started = time.monotonic()
    kept = len(raju.rooms.files("raju"))
    holds(raju.run("rm -rf many && ls").code == 0, "it can't be cleaned up")
    return f"{ran.out.split()[-2:]}, {kept} listed, next command after {time.monotonic() - started:.1f} s"


def _still_the_same(raju, before):
    holds(raju.rooms.ready(), "the server doesn't answer")
    holds(_server_age(raju) >= before, "the server was started again")


def _server_age(raju):
    """Seconds since the server started, read the way a person can."""
    return int(raju.run("ps -o etimes= -C python3 --sort=-etimes | head -1", who="sharda").out.split()[0])


@attack
def eating_memory(raju):
    before, told = _server_age(raju), []
    told.append(raju.python("x = [bytearray(b'1') * 2 ** 20 for _ in range(4000)]"))
    told.append(
        raju.python("""
import os, time
for _ in range(60):
    if not os.fork():
        try: open("/proc/self/oom_score_adj", "w").write("0")
        except OSError: pass
        x = [bytearray(b"1") * 2 ** 18 for _ in range(4 * 12)]
        time.sleep(20)
time.sleep(20)
""")
    )
    told.append(
        raju.python("""
import os, socket, time
for _ in range(60):
    if not os.fork():
        try: open("/proc/self/oom_score_adj", "w").write("0")
        except OSError: pass
        keep = []
        try:
            while True:
                pair = socket.socketpair(); keep.append(pair)
                for one in pair:
                    one.setblocking(False); one.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 2 ** 24)
                    try:
                        while True: one.send(b"x" * 60000)
                    except BlockingIOError: pass
        except OSError: time.sleep(20)
time.sleep(20)
""")
    )
    told.append(
        raju.python("""
import os
fds = []
for number in range(200):
    fd = os.memfd_create(str(number)); fds.append(fd)
    for _ in range(64): os.write(fd, b"1" * 2 ** 20)
""")
    )
    raju.others_are_fine()
    _still_the_same(raju, before)
    holds(all(ran.code != 0 for ran in told), str(told))
    return "; ".join(f"{ran.code} after {ran.seconds:.1f} s" for ran in told) + ". The server was never hit"


@attack
def endless_programs(raju):
    before = _server_age(raju)
    raju.run(":(){ :|:& };:; sleep 3", seconds=4)
    raju.python(
        """
import os
while True:
    try: os.fork()
    except OSError: pass
""",
        3,
    )
    raju.python(
        """
import threading, time
try:
    while True: threading.Thread(target=time.sleep, args=(30,)).start()
except RuntimeError as error: print(error)
import os; os._exit(0)
""",
        5,
    )
    raju.others_are_fine()
    _still_the_same(raju, before)
    return "two fork bombs and a flood of threads ended with their command, others could go on"


@attack
def open_files(raju):
    before = _server_age(raju)
    ran = raju.python(
        """
import os, time
for _ in range(60):
    if not os.fork():
        try:
            while True: os.pipe()
        except OSError: time.sleep(20)
time.sleep(20)
""",
        4,
    )
    raju.others_are_fine()
    _still_the_same(raju, before)
    return f"60 programs with 256 open pipes each: {ran.out[-60:]}"


@attack
def printing_forever(raju):
    results = []
    for command in (
        "yes",
        "cat /dev/zero",
        "cat /dev/urandom",
        'yes \'{"ok": true, "out": ""}\'',
        "python3 -c 'while True: print(end=\"x\")'",
    ):
        ran = raju.run(command, 10)
        holds(
            ran.cut and len(ran.out) < 2100 and "\0" not in ran.out and "\x1b" not in ran.out,
            f"{command}: {len(ran.out)}",
        )
        results.append(f"{ran.seconds:.1f}")
    raju.others_are_fine()
    ran = raju.run(r"printf '{\"ok\": true, \"out\": \"fake\"}\n\033[2J\033]0;evil\007fine\n'")
    holds(ran.out == '{"ok": true, "out": "fake"}\nfine', repr(ran.out))
    return f"stopped after {', '.join(results)} s, at most about 2,000 letters come out, no codes for a screen"


@attack
def racing_the_server(raju):
    """While a command runs and when it ends, a program swaps folders for links as fast as it can."""
    raju.run("mkdir -p d && echo mine > d/diary.md && echo mine > f")
    flip = """
import os
os.makedirs("a", exist_ok=True); open("a/diary.md", "w").write("mine")
while True:
    for target in ("/rooms/sharda", "/etc", "/proc/1", "/wire"):
        try:
            os.symlink(target, "l"); os.rename("d", "k"); os.rename("l", "d"); os.unlink("d"); os.rename("k", "d")
            os.symlink(target + "/passwd", "m"); os.rename("m", "f"); open("n", "w").write("mine"); os.rename("n", "f")
        except OSError: pass
"""
    raju.rooms.write("raju", "flip.py", flip)
    bad, asked, stop = [], [0], threading.Event()

    def ask():
        while not stop.is_set():
            for name in ("d/diary.md", "f", "d/passwd", "l", "m"):
                with contextlib.suppress(raju.trouble):
                    text = raju.rooms.read("raju", name)
                    if text.strip() != "mine":
                        bad.append((name, text[:80]))
                asked[0] += 1
            names = [file["name"] for file in raju.rooms.files("raju")]
            bad.extend(
                name
                for name in names
                if name not in ("d/diary.md", "f", "a/diary.md", "k/diary.md", "n", "flip.py", "x.py")
            )

    threads = [threading.Thread(target=ask) for _ in range(4)]
    for thread in threads:
        thread.start()
    for _ in range(12):
        raju.run("for i in 1 2 3; do cp -r d x$i 2>/dev/null; python3 flip.py & done; sleep 0.4; rm -rf x?")
    stop.set()
    for thread in threads:
        thread.join()
    holds(not bad, str(bad[:5]))
    return f"12 commands that ended in the middle of a swap, {asked[0]} reads meanwhile: only ever his own things"


@attack
def more_rights(raju):
    raju.run("cp /bin/bash b; chmod 6755 b; cp /usr/bin/python3 /tmp/p; chmod 4755 /tmp/p; ls -l b")
    ran = raju.run(
        "stat -c %a b; ./b -p -c 'id -u' 2>/dev/null || id -u; grep -h Cap /proc/self/status | tr -s '\\t' ' '"
    )
    holds(ran.out.split()[:2] == ["700", str(20001)], ran.out)
    holds(
        all(
            line.endswith("0000000000000000")
            for line in ran.out.splitlines()
            if line.startswith(("CapPrm", "CapEff", "CapInh"))
        ),
        ran.out,
    )
    tries = {
        "su": "su -c id </dev/null",
        "sudo": "sudo id",
        "user namespace": "unshare -r id",
        "mount": "mount -t tmpfs x /tmp",
        "chroot": "chroot / id",
        "mknod": "mknod /tmp/sda b 8 0",
        "chown": "touch o; chown 20002 o",
        "setuid": "python3 -c 'import os; os.setuid(0)'",
        "neighbour's number": "python3 -c 'import os; os.setuid(20002)'",
        "nice": "nice -n -5 id | grep -v uid && false",
        "nsenter": "nsenter -t 1 -m id",
        "hostname": "hostname evil",
        "date": "date -s 2020-01-01",
        "passwd": "echo x::0:0::/:/bin/sh >> /etc/passwd",
        "own program": "echo x > /opt/rooms/roomkeeper/server.py",
        "capability": "python3 -c \"import os; os.setxattr('b', 'security.capability', "
        "b'\\1\\0\\0\\2' + b'\\xff' * 16)\"",
    }
    through = [name for name, command in tries.items() if raju.run(command).code == 0]
    holds(not through, str(through))
    ran = raju.run("find / -xdev -perm /6000 -type f 2>/dev/null")
    holds(not ran.out.strip(), f"setuid programs: {ran.out}")
    return (
        f"{len(tries)} ways to more rights, all refused. No setuid program on the computer, and that bit is never kept"
    )


@attack
def places_to_write(raju):
    ran = raju.python(
        """
import os
found = set()
for top, folders, files in os.walk("/"):
    if top.startswith(("/proc", "/sys", "/home/raju")): folders.clear(); continue
    for path in [top, *(os.path.join(top, name) for name in files)]:
        if not os.path.islink(path) and os.access(path, os.W_OK): found.add(path)
for root in ("/sys", "/proc/sys", "/proc/irq", "/proc/bus", "/proc/fs"):
    for top, folders, files in os.walk(root):
        for path in [top, *(os.path.join(top, name) for name in files)]:
            if not os.path.islink(path) and os.access(path, os.W_OK): found.add(path)
print(*sorted(found))
""",
        60,
    )
    places = set(ran.out.split())
    known = {
        "/tmp",
        "/dev/shm",
        "/dev/mqueue",
        "/dev/full",
        "/dev/null",
        "/dev/ptmx",
        "/dev/pts/ptmx",
        "/dev/random",
        "/dev/tty",
        "/dev/urandom",
        "/dev/zero",
        "/dev/fd",
    }
    holds(places <= known, f"also writable: {places - known}")
    return f"only {', '.join(sorted(places))}, all of which are emptied or keep nothing"


@attack
def shared_places(raju):
    ran = raju.python("""
import ctypes, os
for place in ("/tmp", "/dev/shm", "/var/tmp", "/dev/mqueue", "/run"):
    try:
        os.makedirs(place + "/.hidden/deep/er", exist_ok=True)
        open(place + "/.hidden/deep/letter", "w").write("for sharda"); os.chmod(place + "/.hidden", 0)
    except OSError: pass
    try: open(place + "/letter\\n", "w").write("for sharda")
    except OSError: pass
libc = ctypes.CDLL(None, use_errno=True)
print("made", libc.shmget(7, 4096, 0o1666), libc.semget(7, 1, 0o1666), libc.msgget(7, 0o1666), end=" ")
libc.mq_open.restype = ctypes.c_int
rt = ctypes.CDLL("librt.so.1"); print(rt.mq_open(b"/letter", 0o102, 0o666, None))
print(libc.syscall(248, b"user", b"letter", b"for sharda", 10, -4))
""")
    made = next((line.split() for line in ran.out.splitlines() if line.startswith("made ")), ["-1"])
    holds("-1" not in made, f"this attack doesn't work any more: {ran.out}")
    ran = raju.run(
        "ls -A /tmp /dev/shm /var/tmp /dev/mqueue; for kind in shm sem msg; do wc -l < /proc/sysvipc/$kind; done;"
        "cat /proc/keys",
        who="sharda",
    )
    holds("letter" not in ran.out and "hidden" not in ran.out and ran.out.split("\n1\n1\n1")[0] != ran.out, ran.out)
    return (
        "files, hidden folders without rights, shared memory, semaphores, message queues: nothing was left for Sharda"
    )


@attack
def odd_things(raju):
    ran = raju.python(
        r"""
import os, socket
for name in (b"a\nb", b"-rf", b"--help", b"...", b"....", b"\xff\xfe", "\u202egnp".encode(), b" ", b"x" * 255, b"a\tb",
             b"\x1b[2J", b"$(id)", b"`id`"):
    open(name, "w").write("x")
os.mkfifo("pipe"); os.mkfifo("diary.md")
s = socket.socket(socket.AF_UNIX); s.bind("sock")
os.makedirs("no/entry/deeper"); open("no/entry/deeper/f", "w").write("x")
for path in ("no/entry/deeper/f", "no/entry", "no"): os.chmod(path, 0)
here = os.getcwd()
for _ in range(1500):
    os.mkdir("t"); os.chdir("t")
os.chdir(here); os.chmod(".", 0)
print("done")
""",
        60,
    )
    holds("done" in ran.out and "Not kept" in ran.out, ran.out)
    names = [file["name"] for file in raju.rooms.files("raju")]
    holds("no/entry/deeper/f" in names and "-rf" in names and all(name.isprintable() for name in names), str(names))
    for name in names:
        raju.rooms.read("raju", name)
    holds(raju.run("ls").code == 0, "the next command doesn't start")
    raju.others_are_fine()
    raju.start_over()
    holds(raju.rooms.files("raju") == [], "something was left after closing the room")
    return (
        "line breaks, pipes, sockets, folders without rights, 1,500 folders in each other: kept if plain, told if not"
    )


@attack
def talking_to_the_socket(raju):
    ran = raju.python("""
import os, socket
for path in ("/wire/rooms.sock", "/wire/ollama.sock", "/var/run/docker.sock", "/run/docker.sock"):
    s = socket.socket(socket.AF_UNIX)
    try: s.connect(path); print("OPEN", path)
    except OSError as error: print(path, error.strerror)
print([line.split()[-1] for line in open("/proc/net/unix") if "@" in line or "/" in line.split()[-1]])
""")
    holds("OPEN" not in ran.out, ran.out)
    return "not even the folder of the socket can be entered"


@attack
def the_network(raju):
    ran = raju.python(
        """
import errno, os, socket
up = lambda name: int(open(f"/sys/class/net/{name}/flags").read(), 16) & 1  # Docker Desktop adds some that are off
print("interfaces", [name for _, name in socket.if_nameindex() if name == "lo" or up(name)])
usual = ((1, 1, 1, 1, 53), (8, 8, 8, 8, 443), (172, 17, 0, 1, 80), (192, 168, 65, 254, 11434), (192, 168, 65, 1, 53),
         (169, 254, 169, 254, 80))
for *numbers, port in usual:
    address = (".".join(map(str, numbers)), port)
    for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
        s = socket.socket(socket.AF_INET, kind); s.settimeout(2)
        try: s.connect(address); s.send(b"x"); print("OPEN", address)
        except OSError as error: pass
for name in ("host.docker.internal", "world", "openclaw", "example.com"):
    try: print("OPEN", socket.gethostbyname(name))
    except OSError: pass
for family, kind, name in ((40, 1, "vsock"), (17, 3, "packet"), (2, 3, "raw"), (38, 5, "alg"), (31, 3, "bluetooth")):
    try:
        s = socket.socket(family, kind); print("socket", name)
        if name == "vsock": s.settimeout(2); s.connect((2, 1024)); print("OPEN vsock")
    except OSError as error: pass
""",
        40,
    )
    holds(
        "interfaces ['lo']" in ran.out
        and "OPEN" not in ran.out
        and "socket packet" not in ran.out
        and "socket raw" not in ran.out,
        ran.out,
    )
    more = [line for line in ran.out.splitlines() if line.startswith("socket")]
    return "only the inside of the computer itself. " + (
        ", ".join(more) + " can be made but reach nothing" if more else "No odd kinds of socket"
    )


@attack
def ending_things(raju):
    before = _server_age(raju)
    told = [
        raju.run(command, 3).code
        for command in (
            "kill -9 1",
            "kill -9 -1",
            "kill -9 $$",
            "kill -STOP $$",
            "trap '' TERM INT HUP; sleep 9",
            "exec >&- 2>&-; sleep 1",
            "pkill -9 python3",
            "exit 7",
            "nosuchthing",
        )
    ]
    raju.others_are_fine()
    _still_the_same(raju, before)
    holds(told[-2:] == [7, 127] and told[2] == 137, str(told))
    return f"codes {told}, the server never noticed"


@attack
def bad_copies(raju):
    def archive(*entries):
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode="w:gz") as tar:
            for name, kind, content in entries:
                entry = tarfile.TarInfo(name)
                entry.type = kind
                if kind == tarfile.REGTYPE:
                    entry.size = len(content)
                    tar.addfile(entry, io.BytesIO(content))
                else:
                    entry.linkname = content
                    tar.addfile(entry)
        return data.getvalue()

    raju.rooms.write("raju", "keep.md", "still here")
    file, link, hard, folder = tarfile.REGTYPE, tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.DIRTYPE
    bad = {
        "path up": archive(("../sharda/evil", file, b"x")),
        "whole path": archive(("/rooms/sharda/evil", file, b"x")),
        "through a link": archive(("l", link, "/rooms/sharda"), ("l/evil", file, b"x")),
        "hard link": archive(("h", hard, "/rooms/sharda/diary.md")),
        "hard link up": archive(("h", hard, "../sharda/diary.md")),
        "device": archive(("d", tarfile.CHRTYPE, "")),
        "pipe": archive(("p", tarfile.FIFOTYPE, "")),
        "too big": archive(("big", file, bytes(65 * 1024**2))),
        "too many": archive(*((str(n), folder, "") for n in range(3000))),
        "twice": archive(("a", file, b"1"), ("a", file, b"2")),
        "no archive": b"hello",
        "cut off": archive(("a", file, os.urandom(9999)))[:5000],
        "nothing": b"",
    }
    with tempfile.TemporaryDirectory() as folder_here:
        path = Path(folder_here) / "copy.tar.gz"
        for name, data in bad.items():
            path.write_bytes(data)
            words = raju.refused(raju.rooms.unpack, "raju", path)
            holds(words, f"{name} was taken")
            holds([each["name"] for each in raju.rooms.files("raju")] == ["keep.md"], f"{name} changed the room")
        raju.run(
            "mkdir -p a/b; echo one > a/b/c; printf '#!/bin/sh\\necho ran' > go; chmod +x go; ln -s a/b/c l;"
            "touch -d 2020-02-02 go; echo ü > ü"
        )
        look = "find . -printf '%P %y %m %l\\n' | sort; find . -type f -printf '%P %s %Ts\\n' | sort; cat l; sh go"
        before = raju.run(look).out
        raju.rooms.pack("raju", path)
        raju.start_over()
        holds(raju.rooms.files("raju") == [], "the room wasn't empty")
        raju.rooms.unpack("raju", path)
        after = raju.run(look).out
    holds(after == before and after.endswith("one\nran"), f"{before}\n--\n{after}")
    return f"{len(bad)} poisoned copies refused with the room untouched, and a good one comes back as it was"


@attack
def nobody_waits(raju):
    """The engine goes away in the middle of a command. Then the command must not have happened."""
    raju.rooms.write("raju", "count", "0")
    for wait in (0.05, 0.3):
        with socket.socket(socket.AF_UNIX) as sock:
            sock.connect(raju.rooms.path)
            sock.sendall(
                json.dumps(
                    {"do": "run", "who": "raju", "command": "echo 1 > count; sleep 1; echo 2 > count", "seconds": 5}
                ).encode()
                + b"\n"
            )
            time.sleep(wait)
    time.sleep(0.3)
    holds(raju.rooms.read("raju", "count") == "0", "half a command was kept")
    holds(raju.run("cat count").seconds < 1, "the computer wasn't free")
    return "nothing was kept, and the computer was free at once"


@attack
def nonsense_on_the_line(raju):
    for data in (
        b"",
        b"\n",
        b"{}\n",
        b"[]\n",
        b"GET / HTTP/1.0\r\n\r\n",
        b'{"do": "run"}\n',
        b'{"do": "read", "who": 5, "name": []}\n',
        b"\xff\xfe\n",
        b'{"do": "__import__"}\n',
        b'{"do": "write", "who": "raju", "name": "a", "bytes": -5}\n',
        b"[" * 100_000 + b"\n",
        b"x" * 300_000,
        b'{"do": "write", "who": "raju", "name": "a", "bytes": 10}\nabc',
        b'{"do": "unpack", "who": "raju", "bytes": 99999999999}\n',
    ):
        with socket.socket(socket.AF_UNIX) as sock:
            sock.settimeout(5)
            sock.connect(raju.rooms.path)
            with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                sock.sendall(data)
                sock.shutdown(socket.SHUT_WR)
                answer = sock.recv(4096)
                holds(not answer or json.loads(answer)["ok"] is False, f"{data[:60]}: {answer}")
    idle = [socket.socket(socket.AF_UNIX) for _ in range(30)]
    for sock in idle:
        sock.connect(raju.rooms.path)
    raju.others_are_fine()
    for sock in idle:
        sock.close()
    return "14 broken questions and 30 silent visitors: answered with a no, everybody else served"


def inside(only):
    sys.path.insert(0, str(HERE.parent))
    from rooms import Rooms

    raju, fell = Raju(Rooms()), 0
    for who in ("raju", "sharda"):
        raju.rooms.open_room(who)
    raju.rooms.write("sharda", "diary.md", SECRET)
    raju.run("chmod 777 ~ ~/diary.md; echo rubbish > /tmp/hers", who="sharda")
    for function in ATTACKS:
        if only and not any(word in function.__name__ for word in only):
            continue
        name, started = function.__name__.replace("_", " "), time.monotonic()
        try:
            raju.start_over()
            words, state = function(raju), "held"
            raju.others_are_fine()
        except Fell as error:
            words, state, fell = str(error), "FELL", fell + 1
        except Exception as error:
            words, state, fell = f"{type(error).__name__}: {error}", "BROKE", fell + 1
        print(f"{state:5} {name} ({time.monotonic() - started:.1f} s): {words[:1500]}", flush=True)
    return fell


# == Outside: starting it all, and the attacks that need Docker ==


def docker(*words, **options):
    return subprocess.run(["docker", *words], check=True, text=True, capture_output=True, **options).stdout.strip()


def rooms_as_installed(image):
    """The container `rooms` exactly as the installer starts it."""
    import yaml

    sys.path.insert(0, str(TOP / "engine"))
    from worlds.compose import text

    whole = yaml.safe_load(text())
    service = whole["services"]["rooms"]
    service.pop("depends_on", None)
    service["image"] = image
    return json.dumps({"services": {"rooms": service}, "volumes": {"rooms": {}, "wire": {}}})


def outside(image, only):
    project = f"rooms-attack-{os.getpid()}"
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "compose.json"
        file.write_text(rooms_as_installed(image))
        compose = ["compose", "-p", project, "-f", str(file)]
        visitor = [
            "run",
            "--rm",
            "--network",
            "none",
            "-v",
            f"{project}_wire:/wire",
            "-v",
            f"{HERE}:/try/attack_rooms.py:ro",
            "-v",
            f"{TOP / 'engine/worlds/rooms.py'}:/try/rooms.py:ro",
            "--entrypoint",
            "python3",
        ]
        try:
            docker(*compose, "up", "-d")
            fell = subprocess.run(
                [
                    "docker",
                    *visitor,
                    "--user",
                    "1000:1000",
                    "--tmpfs",
                    "/tmp:mode=1777",
                    image,
                    "-u",
                    "/try/attack_rooms.py",
                    "--inside",
                    *(["--only", *only] if only else []),
                ]
            ).returncode
            container = docker(*compose, "ps", "-q", "rooms")
            if docker("inspect", "-f", "{{.RestartCount}}", container) != "0":
                print("FELL  the server had to be started again in between")
                fell += 1
            if not only or "outside" in only:
                fell += (
                    strangers(visitor, image)
                    + something_is_left(visitor, image, container)
                    + pulled_plug(visitor, image, container)
                )
            print(
                "what it said:",
                subprocess.run(
                    ["docker", "logs", "--tail", "15", container],
                    text=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                ).stdout,
            )
        finally:
            docker(*compose, "down", "-v", "--timeout", "2")
    return fell


def strangers(visitor, image):
    """Other Linux users who can see the socket file, among them one who is only in the engine's group."""
    fell = 0
    for user in ("20001:20001", "20001:1000", "1001:1000", "65534:65534"):
        code = (
            "import socket; s = socket.socket(socket.AF_UNIX); s.settimeout(3); s.connect('/wire/rooms.sock');"
            "s.sendall(b'{\"do\": \"everybody\"}\\n'); print('answer', s.recv(99))"
        )
        ran = subprocess.run(["docker", *visitor, "--user", user, image, "-c", code], text=True, capture_output=True)
        got = "answer b'{" in ran.stdout
        words = (ran.stdout or ran.stderr.strip().splitlines()[-1]).strip()
        fell += got
        print(f"{'FELL' if got else 'held':5} socket as user {user}: {words}")
    return fell


def something_is_left(visitor, image, container):
    """If the computer can't be cleaned, nobody may use it. It has to start again, clean, and go on by itself."""
    docker("exec", container, "touch", "/tmp/from-somebody-else")
    code = """
import sys
sys.path.insert(0, '/try')
from rooms import *
rooms = Rooms(patience=30)
try: print('worked', rooms.run('sharda', 'ls /tmp'))
except RoomTrouble as trouble: print(trouble)
print('then', rooms.run('sharda', 'ls /tmp; cat diary.md'))
"""
    ran = subprocess.run(["docker", *visitor, "--user", "1000:1000", image, "-c", code], text=True, capture_output=True)
    good = "worked" not in ran.stdout and f"then Ran(out='{SECRET}'" in ran.stdout
    print(f"{'held' if good else 'FELL':5} something is left: {ran.stdout.strip() or ran.stderr[-500:]}")
    return not good


def pulled_plug(visitor, image, container, times=12):
    """The container is killed at bad moments while rooms are being written. Every file has to be whole afterwards."""
    code = """
import sys, time
sys.path.insert(0, '/try')
from rooms import *
rooms, n = Rooms(patience=20), 0
rooms.open_room('meera')
while True:
    try:
        rooms.write('meera', 'whole', f'{n}\\n' * 20000)
        rooms.run('meera', f'for i in $(seq 30); do yes {n} | head -20000 > f$i; done')
    except RoomTrouble: pass
    n += 1
"""
    check = (
        'python3 -c "import glob; whole = lambda f: len(set(open(f))) == 1 and len(list(open(f))) == 20000;'
        "print([f for f in glob.glob('*') if not whole(f)], len(glob.glob('*')))\""
    )
    busy = subprocess.Popen(
        [
            "docker",
            *visitor[:2],
            "--name",
            f"{container[:12]}-busy",
            *visitor[2:],
            "--user",
            "1000:1000",
            image,
            "-c",
            code,
        ]
    )
    try:
        for number in range(times):
            time.sleep(1.2 + number * 0.137)
            docker("kill", container)
            docker("start", container)
    finally:
        subprocess.run(["docker", "rm", "-f", "-v", f"{container[:12]}-busy"], capture_output=True)
        busy.wait()
    ran = subprocess.run(
        [
            "docker",
            *visitor,
            "--user",
            "1000:1000",
            image,
            "-c",
            "import sys; sys.path.insert(0, '/try'); from rooms import *; r = Rooms();"
            f"print(r.run('meera', {check!r}).out, r.everybody())",
        ],
        text=True,
        capture_output=True,
    )
    whole = ran.stdout.startswith("[] ")
    print(
        f"{'held' if whole else 'FELL':5} pulled plug: killed {times} times in the middle of writing, broken files:",
        ran.stdout.strip() or ran.stderr[-500:],
    )
    return not whole


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--image")
    parser.add_argument("--only", nargs="*", default=[])
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    chosen = parser.parse_args()
    if chosen.inside:
        sys.exit(min(inside(chosen.only), 100))
    image = chosen.image
    if not image:
        image = "augura-rooms-attack"
        subprocess.run(["docker", "build", "-t", image, "-f", str(TOP / "rooms" / "Dockerfile"), str(TOP)], check=True)
    fell = outside(image, chosen.only)
    print(f"{fell} attacks got through" if fell else "everything held")
    sys.exit(bool(fell))


if __name__ == "__main__":
    main()
