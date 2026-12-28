"""python3 -m roomkeeper: keeps the rooms. python3 -m roomkeeper hello: asks the running one whether it is well."""

import os
import signal
import socket
import sys

from . import computer, server
from .computer import HOME, USERS, Broken, Computer
from .house import House

NEW_CHILDREN_HERE, NO_NEW_RIGHTS, NOBODY_LOOKS_IN = 36, 38, 4  # numbers of prctl


def problems():
    """What is missing for keeping people apart, in words for whoever starts the container."""
    if sys.platform != "linux" or computer.SET_USER is None:
        yield "This only runs on Linux, on amd64 or arm64."
        return
    if os.getuid() != 0:
        yield "It has to start as root, because everybody gets a Linux user of their own."
        return
    with open("/proc/self/status") as file:
        rights = int(next(line for line in file if line.startswith("CapEff:")).split()[1], 16)
    if rights & 0xC0 != 0xC0:
        yield "It needs the rights SETUID and SETGID (cap_add)."
    for path in (HOME, "/tmp", USERS):
        if not os.path.ismount(path):
            yield f"{path} has to be a tmpfs of its own."
    if os.path.ismount(HOME) and (
        os.statvfs(HOME).f_blocks * os.statvfs(HOME).f_frsize > 1024**3 or not os.statvfs(HOME).f_files
    ):
        yield f"The tmpfs on {HOME} needs a size and a number of files (size=64m,nr_inodes=2k)."
    for path in (server.ROOMS, os.path.dirname(server.SOCKET)):
        if not os.path.isdir(path):
            yield f"{path} has to be a volume."
    if any(name != "lo" for _, name in socket.if_nameindex()):
        yield "It must not have a network (network_mode: none)."


def shortcomings():
    """What works, but could be better."""
    if computer.memory_used() == 0:
        yield "the container has no limit for its memory, so a hungry program can slow down your computer (mem_limit)."
    if os.statvfs(HOME).f_flag & os.ST_NOEXEC:
        yield f"nobody can start a script of their own with ./name, because the tmpfs on {HOME} lacks the option exec."


def main():
    missing = list(problems())
    if missing:
        sys.exit("rooms can't start.\n" + "\n".join(f"- {line}" for line in missing))
    for line in shortcomings():
        print(f"rooms: {line}", file=sys.stderr, flush=True)
    os.setgroups([])
    os.umask(0o077)
    for number, value in ((NEW_CHILDREN_HERE, 1), (NO_NEW_RIGHTS, 1), (NOBODY_LOOKS_IN, 0)):
        computer.libc.prctl(number, value, 0, 0, 0)
    computer.write_users()
    screen = Computer()
    try:
        screen.check_clean()
    except Broken as broken:
        server.stop(broken)
    house = House(server.ROOMS, screen)
    door = server.listen(server.SOCKET)
    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))  # a room is never half written, so this is fine at any moment
    print(f"rooms: ready, {len(house.everybody())} rooms", flush=True)
    server.forever(house, door)


def hello():
    os.setgroups([])
    os.setgid(server.ENGINE)
    os.setuid(server.ENGINE)
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(5)
        sock.connect(server.SOCKET)
        sock.sendall(b'{"do": "hello"}\n')
        sys.exit(0 if b'"ok": true' in sock.recv(4096) else 1)


if __name__ == "__main__":
    hello() if sys.argv[1:] == ["hello"] else main()
