"""The engine with a real ledger and a real world, but without OpenClaw: it begins, breaks off, comes back, ends."""
import errno
import json
import os
from pathlib import Path
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from worlds import copies, main
from worlds.settings import Settings, in_container

WORLDS = Path(__file__).resolve().parents[1] / "worlds"
AI = {"kind": "key", "provider": "anthropic", "model": "small-2"}
START = {"do": "start", "world": "chai-stall", "clock": "story", "zone": "Asia/Kolkata"}


class Mind:
    """Nobody ever gets an answer. That is enough to begin a world and to end it."""
    def __init__(self):
        self.who = None

    def start(self):
        pass

    def people(self, who):
        self.who = list(who)

    def think(self, *more, **even):
        from worlds.mind import Trouble
        raise Trouble("gone", "Nobody thinks in this test.", None)

    try_out = think

    def ai(self):
        return {
            "words": "nobody",
            "state": "gone",
            "seconds": None,
            "today": {"thoughts": 0, "tokens": 0, "cost": None},
        }

    def claude(self):
        return {"state": "off", "command": "worlds claude"}

    def stop(self):
        pass


class Rooms:
    """Rooms in the memory. `broken` makes them fail."""
    def __init__(self):
        self.rooms, self.broken = {}, False

    def _there(self):
        if self.broken:
            raise OSError("no such socket")

    def open_room(self, who):
        self._there()
        self.rooms.setdefault(who, {})

    def everybody(self):
        self._there()
        return list(self.rooms)

    def files(self, who):
        return [{"name": name, "bytes": len(text), "changed": 1} for name, text in self.rooms.get(who, {}).items()]

    def read(self, who, name):
        self._there()
        return self.rooms[who][name]

    def pack(self, who, path):
        self._there()
        Path(path).write_text(json.dumps(self.rooms[who]))

    def close_room(self, who):
        self.rooms.pop(who, None)


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder, self.rooms = Path(folder.name), Rooms()
        self.app = self.make()

    def make(self):
        app = main.App(self.folder, WORLDS, Settings(self.folder, "http://127.0.0.1:9"), Mind(), self.rooms)
        self.addCleanup(app.stop)
        return app

    def ready(self, app=None):
        (app or self.app).settings.put(ai=AI, trial={"ai": AI, "trial": {"state": "good", "words": "fine"}})

    def restart(self):
        self.app.stop()
        self.app = self.make()
        self.app.open()
        return self.app


class Beginning(Case):
    def test_it_says_what_is_missing(self):
        for change, words in (
            (lambda: None, "Choose an AI first"),
            (lambda: self.app.settings.put(ai=AI), "can't think yet"),
            (self.ready, None),
        ):
            change()
            answer = self.app.do(START)
            self.assertEqual(answer["ok"], words is None, answer)
            if words:
                self.assertIn(words, answer["words"])
                self.assertFalse(self.app.ledger.exists())
        self.assertEqual(self.app.state()["stage"], "living")
        self.assertIn("Somebody lives here already", self.app.do(START)["words"])

    def test_wrong_wishes(self):
        self.ready()
        for wrong in (
            {"world": "../chai-stall"},
            {"world": "nowhere"},
            {"clock": "yesterday"},
            {"zone": ""},
            {"zone": None},
            {"world": 5},
        ):
            self.assertFalse(self.app.do(START | wrong)["ok"], wrong)
        for body in ({}, {"do": "nothing"}, {"do": 5}, {"do": None}, {"do": ["start"]}):
            self.assertFalse(self.app.do(body)["ok"], body)
        self.assertEqual(self.app.state()["stage"], "setup")

    def test_a_full_disk(self):
        self.ready()
        with mock.patch.object(main.shutil, "disk_usage", return_value=mock.Mock(free=1000)):
            self.assertIn("nearly full", self.app.do(START)["words"])

    def test_a_zone_nobody_knows(self):
        self.assertEqual(main.known_zone("Asia/Kolkata"), "Asia/Kolkata")
        for name in ("Mars/Olympus", "../../etc/passwd", "/etc/passwd", "", "a\nb"):
            self.assertEqual(main.known_zone(name), "UTC")

    def test_a_start_that_breaks_leaves_nothing_behind(self):
        self.ready()
        with mock.patch.object(main, "begin", side_effect=RuntimeError("x")):
            self.assertIn("couldn't be started", self.app.do(START)["words"])
        self.assertFalse(self.app.ledger.exists())
        self.assertIsNone(self.app.settings.get("unfinished"))
        self.assertTrue(self.app.do(START)["ok"])

    def test_the_mind_hears_who_lives_here(self):
        self.ready()
        self.app.do(START)
        self.assertIn("sharda", self.app.mind.who)
        self.assertEqual(self.app.mind.zone(), "Asia/Kolkata")


class ComingBack(Case):
    def test_after_a_restart(self):
        self.ready()
        self.app.do(START)
        self.assertEqual(self.restart().state()["stage"], "living")
        self.assertIn("sharda", self.app.mind.who)

    def test_killed_in_the_middle_of_a_start(self):
        """Once before the ledger has a world in it, and once right after."""
        self.ready()
        wish = {"do": "start", "world": "chai-stall", "clock": "story", "zone": "Asia/Kolkata"}
        for before in (lambda: None, lambda: main.Store(self.app.ledger).close()):
            self.app.settings.put(unfinished=wish)
            before()
            app = self.restart()
            self.assertEqual((app.state()["stage"], app.settings.get("unfinished")), ("living", None))
            app.do({"do": "start_over", "sure": True})
        self.app.do(START)
        self.app.settings.put(unfinished=wish)
        self.assertEqual(self.restart().state()["stage"], "living")

    NONSENSE = "this is no database at all, and it is long enough to see that" * 30

    def test_a_ledger_that_can_not_be_opened(self):
        self.app.ledger.write_text(self.NONSENSE)
        app = self.restart()
        state = app.state()
        self.assertEqual((state["stage"], state["picture"]), ("setup", None))
        self.assertIn("couldn't be opened", state["trouble"])
        self.ready(app)
        self.assertTrue(app.do(START)["ok"])
        self.assertNotIn("trouble", app.state())
        [aside] = (self.folder / "old").iterdir()
        self.assertEqual((aside / "ledger.db").read_text(), self.NONSENSE)

    def test_a_broken_ledger_and_a_copy_of_yesterday(self):
        self.ready()
        self.app.do(START)
        with mock.patch.object(copies, "today", return_value="2026-05-01"):
            copies.daily(self.folder / "copies", self.app.store, self.rooms, ["sharda"])
        self.app.stop()
        self.app.ledger.write_text(self.NONSENSE)
        state = self.restart().state()
        self.assertEqual(state["stage"], "living")
        self.assertIn("the copy of 2026-05-01", state["trouble"])

    def test_a_ledger_of_a_newer_version_is_left_alone(self):
        self.ready()
        self.app.do(START)
        with self.app.store.write() as db:
            db.execute("PRAGMA user_version=99")
        state = self.restart().state()
        self.assertEqual(state["stage"], "setup")
        self.assertIn("couldn't be opened", state["trouble"])
        self.assertTrue(self.app.ledger.exists())


class FullDisk(Case):
    def setUp(self):
        super().setUp()
        self.ready()
        self.app.do(START)

    @staticmethod
    def no_room():
        """The error SQLite really gives."""
        db = sqlite3.connect(":memory:")
        db.execute("PRAGMA max_page_count=1")
        try:
            db.execute("CREATE TABLE one(two)")
        except sqlite3.OperationalError as error:
            return error
        finally:
            db.close()

    def test_the_page_says_so_and_the_world_goes_on_by_itself(self):
        writer = self.app.store._writer
        writer.execute(f"PRAGMA max_page_count={writer.execute('PRAGMA page_count').fetchone()[0]}")
        with mock.patch.object(main.shutil, "disk_usage", return_value=mock.Mock(free=1000)):
            answers = [self.app.do({"do": "note", "to": "raju", "words": f"{n} " * 100}) for n in range(200)]
            self.assertEqual((answers[-1]["words"], self.app.state()["trouble"]), (main.NO_ROOM, main.NO_ROOM))
        with mock.patch.object(self.app.settings, "put", side_effect=OSError(errno.ENOSPC, "x")):
            limits = {"thoughts_a_day": 100, "tokens_a_day": None, "pace": "calm"}
            self.assertEqual(self.app.do({"do": "limits", "limits": limits})["words"], main.NO_ROOM)
        writer.execute("PRAGMA max_page_count=1000000")
        until = time.monotonic() + 5
        while "trouble" in self.app.state() and time.monotonic() < until:
            time.sleep(0.05)
        self.assertNotIn("trouble", self.app.state())

    def test_after_a_restart_the_world_comes_back_when_there_is_room(self):
        with mock.patch.object(main, "Life", side_effect=self.no_room()):
            app = self.restart()
            state = app.state()
            self.assertEqual((state["stage"], state["trouble"]), ("setup", main.NO_ROOM))
            app._go_on()
            self.assertEqual(app.state()["trouble"], main.NO_ROOM)
        with mock.patch.object(app.over, "wait", side_effect=[False, True]):
            app._care()
        state = app.state()
        self.assertEqual((state["stage"], state.get("trouble")), ("living", None))
        self.assertFalse((self.folder / "old").exists())

    def test_no_room_to_open_the_ledger_is_no_broken_ledger(self):
        import resource  # Windows has none

        with mock.patch.object(copies, "today", return_value="2026-05-01"):
            copies.daily(self.folder / "copies", self.app.store, self.rooms, [])
        self.app.stop()
        soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
        self.addCleanup(resource.setrlimit, resource.RLIMIT_FSIZE, (soft, hard))
        resource.setrlimit(resource.RLIMIT_FSIZE, (20_000, hard))  # ledger.db-shm needs 32 KB
        app = self.restart()
        resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))
        self.assertEqual((app.state()["stage"], app.state()["trouble"]), ("setup", main.NO_ROOM))
        self.assertFalse((self.folder / "old").exists())
        with mock.patch.object(app.over, "wait", side_effect=[False, True]):
            app._care()
        self.assertEqual((app.state()["stage"], app.state().get("trouble")), ("living", None))

    def test_a_broken_ledger_waits_for_room_for_the_copy(self):
        with mock.patch.object(copies, "today", return_value="2026-05-01"):
            copies.daily(self.folder / "copies", self.app.store, self.rooms, [])
        self.app.stop()
        self.app.ledger.write_text(ComingBack.NONSENSE)

        def copyfile(_, target):
            Path(target).touch()  # the empty file is there before the error is
            raise OSError(errno.ENOSPC, "x")

        with mock.patch.object(main.shutil, "copyfile", copyfile):
            app = self.restart()
        self.assertEqual((app.state()["stage"], app.state()["trouble"]), ("setup", main.NO_ROOM))
        self.assertEqual(app.ledger.read_text(), ComingBack.NONSENSE)
        with mock.patch.object(app.over, "wait", side_effect=[False, True]):
            app._care()
        self.assertEqual(app.state()["stage"], "living")
        self.assertIn("the copy of 2026-05-01", app.state()["trouble"])


class Ending(Case):
    def setUp(self):
        super().setUp()
        self.ready()
        self.app.do(START)
        self.rooms.rooms["sharda"] = {"plan.md": "more sugar"}

    def test_start_over_keeps_a_copy(self):
        self.assertFalse(self.app.do({"do": "start_over"})["ok"])
        self.assertFalse(self.app.do({"do": "start_over", "sure": "yes"})["ok"])
        answer = self.app.do({"do": "start_over", "sure": True})
        self.assertTrue(answer["ok"], answer)
        [old] = (self.folder / "old").iterdir()
        self.assertGreater((old / "ledger.db").stat().st_size, 1000)
        self.assertIn("more sugar", (old / "rooms" / "sharda.tar.gz").read_text())
        self.assertEqual((self.app.state()["stage"], self.app.ledger.exists(), self.app.mind.who), ("setup", False, []))
        self.assertNotIn("sharda", self.rooms.rooms)
        self.assertTrue(self.app.do(START)["ok"])

    def test_killed_in_the_middle_of_the_end(self):
        self.app.settings.put(unfinished={"do": "start_over", "copy": "2026-01-01-120000"})
        app = self.restart()
        self.assertEqual((app.state()["stage"], app.ledger.exists()), ("setup", False))
        self.assertTrue((self.folder / "old" / "2026-01-01-120000" / "ledger.db").exists())

    def test_nothing_is_deleted_without_a_copy(self):
        with mock.patch.object(copies, "make", side_effect=OSError("no space left on device")):
            answer = self.app.do({"do": "start_over", "sure": True})
        self.assertIn("nothing was deleted", answer["words"])
        self.assertEqual(self.app.state()["stage"], "living")
        self.assertIn("sharda", self.rooms.rooms)

    def test_without_the_rooms(self):
        """The old files are still there then. Nobody who moves in later may find them."""
        self.rooms.broken = True
        answer = self.app.do({"do": "start_over", "sure": True})
        self.assertTrue(answer["ok"])
        self.assertIn("isn't in the copy", answer["words"])
        self.rooms.broken = False
        self.app.do(START)
        self.assertEqual(self.rooms.files("sharda"), [])

    def test_two_at_once(self):
        with self.app.changing:
            self.assertIn("One moment", self.app.do({"do": "start_over", "sure": True})["words"])
            self.assertIn("One moment", self.app.do(START)["words"])


class Looking(Case):
    def test_a_file_in_a_room(self):
        self.ready()
        with self.assertRaises(main.Refused):
            self.app.file("sharda", "plan.md")
        self.app.do(START)
        self.rooms.rooms["sharda"] = {"plan.md": "more sugar"}
        self.assertEqual(self.app.file("sharda", "plan.md"), {"name": "plan.md", "text": "more sugar"})
        for who, name in (("nobody", "plan.md"), ("sharda", ""), ("../x", "plan.md")):
            with self.assertRaises(main.Refused):
                self.app.file(who, name)

    def test_a_picture_that_breaks_does_not_take_the_page_down(self):
        self.ready()
        self.app.do(START)
        whole = self.app.state()
        with mock.patch.object(main.picture, "picture", side_effect=KeyError("x")):
            broken = self.app.state()
        self.assertEqual(
            broken["picture"]["world"] if "world" in broken["picture"] else 0, whole["picture"].get("world", 0)
        )
        self.assertIn("little old", broken["trouble"])
        json.dumps(whole)


class Copying(Case):
    def test_one_a_day_and_seven_of_them(self):
        self.ready()
        self.app.do(START)
        self.rooms.rooms["sharda"] = {"plan.md": "more sugar"}
        folder = self.folder / "copies"
        for day in range(1, 11):
            with mock.patch.object(copies, "today", return_value=f"2026-05-{day:02d}"):
                for _ in range(2):
                    self.assertTrue(copies.daily(folder, self.app.store, self.rooms, ["sharda"]))
        self.assertEqual(
            [copy.name for copy in sorted(folder.iterdir())], [f"2026-05-{day:02d}" for day in range(4, 11)]
        )
        store = main.Store(folder / "2026-05-10" / "ledger.db")
        self.assertEqual(main.living(store)["world"], "chai-stall")
        store.close()
        self.rooms.broken = True
        with mock.patch.object(copies, "today", return_value="2026-05-11"):
            self.assertTrue(copies.daily(folder, self.app.store, self.rooms, ["sharda"]))
        self.assertTrue((folder / "2026-05-11" / "ledger.db").exists())


class Program(unittest.TestCase):
    """The real program as a process of its own."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        with socket.create_server(("127.0.0.1", 0)) as free:
            self.port = free.getsockname()[1]
        with socket.create_server(("127.0.0.1", 0)) as free:
            meter = free.getsockname()[1]
        self.folder = folder.name
        self.env = os.environ | {
            "AW_FOLDER": folder.name,
            "AW_PORT": str(self.port),
            "AW_LISTEN": "127.0.0.1",
            "AW_OLLAMA": "http://127.0.0.1:9",
            "AW_CLAW": folder.name + "/claw",
            "AW_METER_PORT": str(meter),
            "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "engine"),
        }

    def job(self, *words):
        return subprocess.run(
            [sys.executable, "-m", "worlds", *words], env=self.env, capture_output=True, text=True, timeout=20
        )

    def test_check(self):
        self.assertEqual(self.job("check", str(WORLDS / "chai-stall")).returncode, 0)
        wrong = self.job("check", "/nowhere")
        self.assertEqual(wrong.returncode, 1)
        self.assertTrue(wrong.stdout.strip())

    def test_other_words(self):
        self.assertEqual(self.job("dance").returncode, 2)
        self.assertEqual(self.job("help").returncode, 0)
        self.assertIn("services:", self.job("compose").stdout)

    @unittest.skipIf(in_container(), "listens on the port of the container")
    def test_start_link_and_end(self):
        running = subprocess.Popen([sys.executable, "-m", "worlds"], env=self.env, stdout=subprocess.PIPE, text=True)
        self.addCleanup(running.stdout.close)
        self.addCleanup(running.kill)
        until = time.monotonic() + 15
        while self.job("healthz").returncode and time.monotonic() < until:
            time.sleep(0.1)
        self.assertEqual(self.job("healthz").returncode, 0)
        link = self.job("link").stdout.strip()
        self.assertRegex(link, rf"^http://127\.0\.0\.1:{self.port}/#[A-Za-z0-9_-]{{32}}$")
        second = self.job()
        self.assertEqual(second.returncode, 1)
        self.assertIn("already looks after", second.stdout)
        running.send_signal(signal.SIGTERM)
        self.assertEqual(running.wait(15), 0)
        said = running.stdout.read()
        self.assertIn("The page is at", said)
        self.assertNotIn(link.split("#")[1], said)


if __name__ == "__main__":
    unittest.main()
