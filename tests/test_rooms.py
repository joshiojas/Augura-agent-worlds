"""The rooms from the engine's side: the client, the socket and what the server does with a question.

The computer on which commands run needs Linux users of its own and is a stand-in here, one that works as whoever runs
the tests. tests/attack_rooms.py tries the real one.
"""

import contextlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

if sys.platform != "linux":
    raise unittest.SkipTest("the rooms run on Linux only, elsewhere they are in a container")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "rooms"))

from roomkeeper import __main__ as start  # noqa: E402
from roomkeeper import computer, server  # noqa: E402
from roomkeeper.computer import Printed, Ran, plain  # noqa: E402
from roomkeeper.folders import Folder, Limits, copy  # noqa: E402
from roomkeeper.house import House  # noqa: E402

from worlds.rooms import Rooms, RoomTrouble  # noqa: E402


class StandInComputer:
    limits = Limits(10**6, 40)

    def run(self, person, room, command, seconds, keep, wanted, ahead=0, zone="UTC"):
        with tempfile.TemporaryDirectory() as home:
            with Folder(home) as folder:
                copy(room, folder, self.limits)
                ran = subprocess.run(
                    ["bash", "-c", command],
                    cwd=home,
                    text=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    env={
                        "PATH": os.environ["PATH"],
                        "WHO": f"{person.name} {person.number}",
                        "ZONE": f"{zone} {ahead}",
                    },
                )
                keep(folder)
        return Ran(ran.stdout.strip(), ran.returncode, False, 0.1)


class WithRooms(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.top = Path(temporary.name)
        (self.top / "rooms").mkdir()
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(server, "may_ask", lambda sock: True).start()
        self.house, self.door = House(str(self.top / "rooms"), StandInComputer()), socket.socket(socket.AF_UNIX)
        self.addCleanup(self.door.close)
        self.door.bind(str(self.top / "sock"))
        self.door.listen()
        threading.Thread(target=self.serve, daemon=True).start()
        self.rooms = Rooms(self.top / "sock", patience=0)
        self.rooms.open_room("raju")

    def serve(self):
        with contextlib.suppress(OSError):
            server.forever(self.house, self.door)

    def trouble(self, function, *arguments):
        with self.assertRaises(RoomTrouble) as caught:
            function(*arguments)
        self.assertEqual(str(caught.exception), caught.exception.words)
        return caught.exception


class Files(WithRooms):
    def test_write_and_read(self):
        self.rooms.write("raju", "plans/monday.md", "चाय ₹10\n")
        self.rooms.write("raju", "diary.md", "one")
        self.rooms.write("raju", "~/diary.md", "two")
        self.assertEqual(self.rooms.read("raju", "/home/raju/plans/monday.md"), "चाय ₹10\n")
        self.assertEqual(self.rooms.read("raju", "diary.md"), "two")
        files = self.rooms.files("raju")
        self.assertEqual([(file["name"], file["bytes"]) for file in files], [("diary.md", 3), ("plans/monday.md", 16)])
        self.assertLess(abs(files[0]["changed"] / 1000 - time.time()), 60)

    def test_what_cannot_be_is_said_in_plain_words(self):
        self.rooms.write("raju", "plans/a.md", "x")
        read, write = self.rooms.read, self.rooms.write
        self.assertIn(
            "no file called notes.md in your room. You have plans/a.md.", self.trouble(read, "raju", "notes.md").words
        )
        self.assertIn("plans is a folder", self.trouble(read, "raju", "plans").words)
        self.assertIn("in your own room", self.trouble(read, "raju", "../sharda/diary.md").words)
        self.assertIn("plans is a folder", self.trouble(write, "raju", "plans", "x").words)
        self.assertIn("plans/a.md isn't a folder", self.trouble(write, "raju", "plans/a.md/b.md", "x").words)
        self.assertIn("isn't a name", self.trouble(write, "raju", "a\nb", "x").words)
        self.assertIn("too long", self.trouble(write, "raju", "long", "x" * 300_000).words)
        self.assertIn("too long", self.trouble(write, "raju", "long", "x" * 3_000_000).words)
        self.assertEqual("You have no room.", self.trouble(write, "sharda", "a", "x").words)
        self.assertIn("nobody with that name", self.trouble(read, "../raju", "a").words)
        self.assertFalse(self.trouble(read, "raju", "notes.md").fault)

    def test_a_full_room(self):
        for number in range(5):
            self.rooms.write("raju", f"{number}", "x" * 190_000)
        self.assertIn("no space left", self.trouble(self.rooms.write, "raju", "more", "x" * 190_000).words)
        self.rooms.write("raju", "4", "y" * 190_000)  # in place of the old one there is space
        self.rooms.run("raju", "rm *; mkdir $(seq 39)")
        self.rooms.write("raju", "last", "x")
        self.assertIn("no space left", self.trouble(self.rooms.write, "raju", "one more", "x").words)

    def test_long_files_and_files_that_are_no_text(self):
        self.rooms.run(
            "raju", "yes | head -c 500000 > long; printf 'a\\0b' > binary; printf '\\xff' > odd; ln -s long link"
        )
        text = self.rooms.read("raju", "long")
        self.assertEqual(text[:100_000], "y\n" * 50_000)
        self.assertIn("500,000 bytes", text[100_000:])
        self.assertIn("isn't a text", self.trouble(self.rooms.read, "raju", "binary").words)
        self.assertEqual(self.rooms.read("raju", "odd"), "\ufffd")
        self.assertIn("is a link", self.trouble(self.rooms.read, "raju", "link").words)
        self.assertNotIn("link", [file["name"] for file in self.rooms.files("raju")])


class Commands(WithRooms):
    def test_a_command_changes_the_room(self):
        self.rooms.write("raju", "a", "1")
        ran = self.rooms.run(
            "raju", "cat a; echo 2 > b; rm a; echo $WHO $ZONE; exit 3", ahead=90_000, zone="Asia/Kolkata"
        )
        self.assertEqual((ran.out, ran.code, ran.cut), ("1raju 20001 Asia/Kolkata 90", 3, False))
        self.assertEqual([file["name"] for file in self.rooms.files("raju")], ["b"])

    def test_commands_that_make_no_sense(self):
        for command, words in (("  ", "no command"), ("x" * 30_000, "too long"), ("a\0b", "empty letter")):
            self.assertIn(words, self.trouble(self.rooms.run, "raju", command).words)
        self.assertEqual(self.trouble(self.rooms.run, "sharda", "ls").words, "You have no room.")

    def test_one_after_the_other(self):
        """Everybody at once, and still nobody sits at the computer while somebody else does."""
        lock, seen = self.top / "lock", []
        people = [f"p{number}" for number in range(8)]

        def work(who):
            self.rooms.open_room(who)
            for _ in range(3):
                seen.append(self.rooms.run(who, f"mkdir {lock} && sleep 0.02 && rmdir {lock}").code)
                self.rooms.write(who, "note", who)
                self.rooms.files("raju")

        threads = [threading.Thread(target=work, args=(who,)) for who in people]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(seen, [0] * 24)
        self.assertEqual([self.rooms.read(who, "note") for who in people], people)
        self.assertEqual(len(set(self.house.numbers.values())), 9)

    def test_zones(self):
        self.assertEqual(computer.zone("Asia/Kolkata"), "Asia/Kolkata")
        for name in ("../../etc/passwd", "", "Asia", "Nowhere/Land", ":/etc/passwd", "UTC\nLD_PRELOAD=x"):
            self.assertEqual(computer.zone(name), "UTC")


class RoomsThemselves(WithRooms):
    def test_closing_deletes(self):
        self.rooms.write("raju", "secret", "x")
        self.rooms.close_room("raju")
        self.rooms.close_room("raju")
        self.assertEqual((self.rooms.everybody(), self.rooms.files("raju")), ([], []))
        self.assertEqual(os.listdir(self.top / "rooms"), [".numbers.json"])
        self.rooms.open_room("raju")
        self.rooms.open_room("raju")
        self.assertEqual((self.rooms.everybody(), self.rooms.files("raju")), (["raju"], []))

    def test_a_copy(self):
        self.rooms.write("raju", "plans/a", "x" * 1000)
        self.rooms.pack("raju", self.top / "raju.tar.gz")
        self.rooms.write("raju", "plans/a", "changed")
        self.rooms.write("raju", "b", "new")
        self.rooms.unpack("raju", self.top / "raju.tar.gz")
        self.rooms.unpack("sharda", self.top / "raju.tar.gz")
        for who in ("raju", "sharda"):
            self.assertEqual([file["name"] for file in self.rooms.files(who)], ["plans/a"])
            self.assertEqual(self.rooms.read(who, "plans/a"), "x" * 1000)
        self.assertEqual(self.trouble(self.rooms.pack, "meera", self.top / "meera.tar.gz").words, "You have no room.")
        self.assertEqual({path.name for path in self.top.iterdir()}, {"rooms", "sock", "raju.tar.gz"})
        (self.top / "bad").write_text("not a copy")
        self.assertIn("isn't a copy", self.trouble(self.rooms.unpack, "raju", self.top / "bad").words)
        self.assertEqual(self.rooms.read("raju", "plans/a"), "x" * 1000)

    def test_after_the_light_went_out(self):
        self.rooms.open_room("sharda")
        self.rooms.open_room("meera")
        rooms = self.top / "rooms"
        (rooms / "raju").rename(rooms / ".old-raju")  # between the old and the new room
        (rooms / ".old-raju" / "diary").write_text("old")
        (rooms / ".new-raju").mkdir()
        (rooms / ".new-sharda").mkdir()  # while the new one was being filled
        (rooms / ".old-meera").mkdir()  # just after the step
        (rooms / ".gone-tanvi").mkdir()  # while a room was being deleted
        (rooms / ".gone-tanvi" / "x").write_text("x")
        (rooms / ".part-1").write_text("half a file")
        numbers = dict(self.house.numbers)
        house = House(str(rooms), StandInComputer())
        self.assertEqual(set(os.listdir(rooms)), {"raju", "sharda", "meera", ".numbers.json"})
        self.assertEqual((house.read("raju", "diary"), house.numbers), ("old", numbers))


class WhenItGoesWrong(WithRooms):
    def test_nobody_is_there(self):
        away = Rooms(self.top / "nowhere", patience=0.3)
        trouble = self.trouble(away.files, "raju")
        self.assertTrue(trouble.fault)
        self.assertIn("doesn't start", trouble.words)
        self.assertFalse(away.ready())
        self.assertTrue(self.rooms.ready())

    def test_it_waits_for_a_server_that_starts(self):
        late = self.top / "late"
        threading.Timer(0.4, lambda: os.symlink(self.top / "sock", late)).start()
        Rooms(late, patience=5).open_room("sharda")
        self.assertIn("sharda", self.rooms.everybody())

    def test_a_mistake_in_the_server(self):
        with (
            mock.patch.object(self.house, "files", side_effect=ZeroDivisionError),
            contextlib.redirect_stderr(open(os.devnull, "w")) as quiet,
        ):
            trouble = self.trouble(self.rooms.files, "raju")
        quiet.close()
        self.assertTrue(trouble.fault)
        self.assertNotIn("Zero", trouble.words)
        self.assertEqual(self.rooms.files("raju"), [])

    def test_a_server_that_starts_again_in_between(self):
        """Whoever asks at that moment gets their answer from the new one. Only a command is never sent twice."""
        true, times = self.house.files, []

        def once_nothing(who):
            times.append(who)
            if len(times) == 1:
                raise ConnectionError
            return true(who)

        with mock.patch.object(self.house, "files", once_nothing):
            self.assertEqual(self.rooms.files("raju"), [])
        self.assertEqual(len(times), 2)
        runs = mock.Mock(side_effect=ConnectionError)
        with (
            mock.patch.object(self.house, "run", runs),
            open(os.devnull, "w") as quiet,
            contextlib.redirect_stderr(quiet),
        ):
            self.assertIn("in the middle", self.trouble(self.rooms.run, "raju", "ls").words)
        self.assertEqual(runs.call_count, 1)

    def test_an_answer_that_breaks_off(self):
        door = socket.socket(socket.AF_UNIX)
        self.addCleanup(door.close)
        door.bind(str(self.top / "short"))
        door.listen()

        def answers():
            short = b'{"ok": true, "bytes": 100}\nabc'
            for words in (b"", b'{"ok": tr', b"hello\n", b"[1, 2", b"", short, short):
                sock = door.accept()[0]
                sock.recv(1000)
                sock.sendall(words)
                sock.close()

        threading.Thread(target=answers, daemon=True).start()
        rooms = Rooms(self.top / "short", patience=0)
        with open(os.devnull, "w") as quiet, contextlib.redirect_stderr(quiet):
            for _ in range(3):
                self.assertTrue(self.trouble(rooms.files, "raju").fault)
            self.trouble(rooms.pack, "raju", self.top / "copy")
        self.assertFalse((self.top / "copy").exists())

    def test_the_way_it_is_written_on_the_line(self):
        with socket.socket(socket.AF_UNIX) as sock:
            sock.connect(str(self.top / "sock"))
            sock.sendall(b'{"do": "write", "who": "raju", "name": "diary.md", "bytes": 5}\nhello')
            self.assertEqual(json.loads(sock.recv(1000)), {"ok": True, "bytes": 0})
        self.assertEqual(self.rooms.read("raju", "diary.md"), "hello")


class Output(unittest.TestCase):
    def printed(self, data):
        given, taken = os.pipe()
        self.addCleanup(os.close, given)
        printed = Printed(given)
        writer = threading.Thread(target=lambda: (os.write(taken, data), os.close(taken)))
        writer.start()
        while printed.take():
            pass
        writer.join()
        return printed.text()

    def test_short(self):
        self.assertEqual(self.printed(b"hello\n"), ("hello\n", False))
        self.assertEqual(self.printed(b""), ("", False))

    def test_long(self):
        text, cut = self.printed("\n".join(map(str, range(9000))).encode())
        self.assertTrue(cut)
        self.assertLess(len(text), 1950)
        self.assertTrue(text.startswith("0\n1\n2\n") and text.endswith("\n8998\n8999"))
        self.assertIn("\n[... a part in the middle was left out", text)

    def test_only_what_can_be_read(self):
        self.assertEqual(
            plain(b"\x1b[31mred\x1b[0m\x07 50%\r100%\r\n\xff\x00ok\xc2\xa0\xe2\x80\xae"), "red 50%\n100%\n\ufffdok "
        )
        self.assertEqual(plain(b"y\n" * 500 + b"z\n"), "y\n[the same line 499 more times]\nz\n")
        self.assertEqual(plain(b"a\n\n\n\n\n\n\n\nb"), "a\n\n\nb")


class NoNetwork(unittest.TestCase):
    """Docker Desktop's Linux puts tunnels that are switched off into every container. Those are no network."""

    def ways_out(self, rights=0xC0, **flags):
        def ioctl(sock, number, question):
            flag = flags[question[:16].rstrip(b"\0").decode()]
            if flag is None:
                raise OSError("nobody knows")
            return question[:16] + flag.to_bytes(2, sys.byteorder) + question[18:]

        names = list(enumerate(flags, 1))
        with mock.patch("socket.if_nameindex", lambda: names), mock.patch("fcntl.ioctl", ioctl):
            return start.ways_out(rights)

    def test_none(self):
        self.assertEqual(self.ways_out(lo=0x49), [])

    def test_a_mac_with_docker_desktop(self):
        self.assertEqual(self.ways_out(lo=0x49, tunl0=0x80, gretap0=0x1002, ip6tnl0=0x80), [])

    def test_a_real_one(self):
        self.assertEqual(self.ways_out(lo=0x49, tunl0=0x80, eth0=0x1043), ["eth0"])

    def test_one_that_somebody_in_here_could_switch_on(self):
        self.assertEqual(self.ways_out(rights=0xC0 | start.NET_ADMIN, lo=0x49, tunl0=0x80), ["tunl0"])

    def test_one_nobody_knows_anything_about(self):
        self.assertEqual(self.ways_out(lo=0x49, odd0=None), ["odd0"])

    def test_the_networks_of_this_computer(self):
        """The real question to Linux, and not the one of the tests above."""
        up = [
            name
            for _, name in socket.if_nameindex()
            if name != "lo" and int(Path(f"/sys/class/net/{name}/flags").read_text(), 16) & 1
        ]
        self.assertEqual(start.ways_out(0), up)


class Memory(unittest.TestCase):
    """Both ways in which Linux tells a container about its memory."""

    def told(self, **files):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        for name, text in files.items():
            path = Path(temporary.name, name.replace("__", "/").replace("_DOT_", "."))
            path.parent.mkdir(exist_ok=True)
            path.write_text(text)
        with mock.patch.object(computer, "CGROUPS", temporary.name):
            return computer.memory_used(), computer.ended_for_memory()

    def test_new(self):
        files = {
            "memory_DOT_stat": "anon 5\nfile 40\nshmem 10\n",
            "memory_DOT_current": "60\n",
            "memory_DOT_events": "low 0\noom 3\noom_kill 2\n",
        }
        self.assertEqual(self.told(memory_DOT_max="100\n", **files), (0.3, 2))
        self.assertEqual(self.told(memory_DOT_max="max\n", **files), (0, 2))

    def test_old(self):
        files = {
            "memory__memory_DOT_stat": "cache 40\nrss 5\nshmem 10\n",
            "memory__memory_DOT_usage_in_bytes": "60\n",
            "memory__memory_DOT_oom_control": "oom_kill_disable 0\nunder_oom 0\noom_kill 1\n",
        }
        self.assertEqual(self.told(memory__memory_DOT_limit_in_bytes="100\n", **files), (0.3, 1))
        self.assertEqual(self.told(memory__memory_DOT_limit_in_bytes="9223372036854771712\n", **files), (0, 1))

    def test_unknown(self):
        self.assertEqual(self.told(), (0, 0))


if __name__ == "__main__":
    unittest.main()
