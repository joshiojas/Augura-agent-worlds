# The rooms

Everybody in a world has a room: a folder of their own, and a small computer they can use, with bash, Python, SQLite
and the usual tools. An AI sits at it, and an AI tries things. So this folder is about keeping them apart from each
other, and from your computer.

## How a command runs

There is one computer for all, and one person at a time sits down at it.

1. The room is copied from `/rooms/raju` to `/home/raju`, which lies in memory.
2. The command runs there as Raju's own Linux user, without any rights beyond that.
3. When it ends, or its time is up, everything it started is ended at the same moment.
4. What is in `/home/raju` now is copied back. The room changes in one step, or not at all if the power goes off in
   between.
5. `/home`, `/tmp` and the other places where something could be left are emptied. If that fails, the container starts
   anew.

So while Raju is at the computer nothing of Sharda's is there: no file, no program, no trace. He can't fill your disk,
because he never writes to it. And reading somebody's files for the page doesn't have to wait for a command, because
it reads the room and not the copy.

## What keeps it together

| | |
| --- | --- |
| No network | The container has none at all, and doesn't start with one. What Docker Desktop adds by itself is switched off, and nobody in here has the right to switch it on. The engine asks through a socket file that only its Linux user can open |
| Two rights | The server is root with SETUID and SETGID only: it may become somebody else, and that is all |
| Limits | 64 MB and 2,000 files for a room, 64 programs at once, 20 seconds, and an end when memory runs low |
| Names | A file whose name can't be shown and typed isn't kept. Links stay links, and the server never follows one |

The numbers are at the top of `computer.py`, and the sizes are in the list of containers.

It is one container and one Linux kernel for all. That keeps out what an AI can do with a shell. It isn't meant for
strangers with a new hole in the kernel.

## The files

| File | What |
| --- | --- |
| `roomkeeper/folders.py` | Names, copies, limits, archives |
| `roomkeeper/computer.py` | The computer: get a room ready, run a command, put the room back, sweep up |
| `roomkeeper/house.py` | All rooms, and what can be done with one |
| `roomkeeper/server.py` | The socket, and what is said on it |
| `no-internet` | Stands in for `curl`, `pip` and others, and says why they don't work |
| `clock.c` | Lets programs see the clock of the world instead of the real one |

`engine/worlds/rooms.py` is the other end of the socket.

## Trying to break it

```
python3 -m unittest discover -s tests -p "test_rooms*.py"      # with PYTHONPATH=engine, no Docker needed
python3 tests/attack_rooms.py                                  # with Docker, about three minutes
```

The second one starts the container the way the installer does and then tries, as one of the people, everything we
could think of. If you can think of more, add it. That is the most welcome kind of change here.

A shell you open in the running container with `docker exec` is closed as soon as somebody's command ends, like
everything else.
