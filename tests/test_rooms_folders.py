"""What the rooms do with files: names, copies, limits, archives. No Docker and no special rights are needed."""

import io
import os
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

if sys.platform != "linux":
    raise unittest.SkipTest("the rooms run on Linux only, elsewhere they are in a container")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "rooms"))

from roomkeeper.folders import Folder, Full, Limits, No, choose, copy, good_name, own_path, pack, unpack  # noqa: E402

ROOMY = Limits(10**7, 1000)


class Names(unittest.TestCase):
    def test_a_name_that_can_be_shown_and_typed(self):
        for name in (
            "diary.md",
            "my plan 2.txt",
            "-rf",
            "...",
            ".hidden",
            "über.txt",
            "चाय.md",
            "🫖.txt",
            "$(id)",
            "a\\b",
        ):
            self.assertTrue(good_name(name), name)
        for name in (
            "",
            ".",
            "..",
            "a/b",
            "a\nb",
            "a\0b",
            "a\tb",
            "\x1b[2J",
            " a",
            "a ",
            "\u202egnp",
            "\udcff",
            "x" * 101,
            "चाय" * 33,
        ):
            self.assertFalse(good_name(name), repr(name))

    def test_what_people_call_their_own_files(self):
        for name in ("diary.md", " diary.md ", "~/diary.md", "./diary.md", "/home/raju/diary.md"):
            self.assertEqual(own_path(name, "/home/raju"), "diary.md")
        self.assertEqual(own_path("plans/monday.md", "/home/raju"), "plans/monday.md")

    def test_somebody_elses_files(self):
        for name in (
            "../sharda/diary.md",
            "/home/sharda/diary.md",
            "/rooms/sharda/diary.md",
            "/home/raju/../sharda/x",
            "a/../../x",
            "/",
            "..",
            "~/..",
        ):
            with self.assertRaisesRegex(No, "your own room"):
                own_path(name, "/home/raju")
        for name in ("", "~/", "a//b", "a/", "a\nb", "/".join("abcdefghijklm")):
            with self.assertRaisesRegex(No, "isn't a name"):
                own_path(name, "/home/raju")


class InFolders(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.top = Path(temporary.name)

    def folder(self, name):
        (self.top / name).mkdir(exist_ok=True)
        folder = Folder(str(self.top / name))
        self.addCleanup(folder.close)
        return folder

    def made(self, name="one"):
        folder, top = self.folder(name), self.top / name
        (top / "plans" / "deep").mkdir(parents=True)
        (top / "diary.md").write_text("dear diary")
        (top / "plans" / "deep" / "go.sh").write_text("echo hi")
        (top / "plans" / "deep" / "go.sh").chmod(0o4755)
        (top / "latest").symlink_to("/etc/passwd")
        os.utime(top / "diary.md", ns=(10**18, 10**18))
        return folder


class Things(InFolders):
    def test_what_is_there(self):
        things, odd = self.made().things()
        self.assertEqual(
            {thing.path: (thing.kind, thing.mode) for thing in things},
            {
                "diary.md": ("file", 0o600),
                "latest": ("link", 0o700),
                "plans": ("folder", 0o700),
                "plans/deep": ("folder", 0o700),
                "plans/deep/go.sh": ("file", 0o700),
            },
        )
        self.assertEqual(odd, [])
        self.assertEqual({thing.path: thing.target for thing in things}["latest"], "/etc/passwd")

    def test_odd_things_are_named_and_left_out(self):
        folder = self.folder("odd")
        os.mkfifo(self.top / "odd" / "pipe")
        (self.top / "odd" / "a\nb").write_text("x")
        (self.top / "odd" / "fine").write_text("x")
        open(os.fsencode(self.top / "odd") + b"/\xff", "w").close()
        things, odd = folder.things()
        self.assertEqual([thing.path for thing in things], ["fine"])
        self.assertEqual(set(odd), {"pipe", "a\nb", "\udcff"})

    def test_dates_from_the_future_are_from_now(self):
        folder = self.made()
        os.utime(self.top / "one" / "diary.md", (4e9, 4e9))
        self.assertLess(folder.look("diary.md").changed, 4 * 10**18)

    def test_a_folder_that_keeps_its_owner_out(self):
        folder = self.made()
        (self.top / "one" / "plans" / "deep" / "go.sh").chmod(0)
        (self.top / "one" / "plans" / "deep").chmod(0)
        (self.top / "one" / "plans").chmod(0)
        self.assertEqual(len(folder.things()[0]), 5)
        with folder.open("plans/deep/go.sh") as file:
            self.assertEqual(file.read(), b"echo hi")


class Opening(InFolders):
    def test_links_are_never_followed(self):
        folder = self.made()
        (self.top / "one" / "elsewhere").symlink_to(self.top)
        for path in ("latest", "elsewhere/one/diary.md"):
            with self.assertRaises(OSError):
                folder.open(path)
        self.assertIsNone(folder.look("elsewhere/one/diary.md"))
        with self.assertRaises(OSError):
            folder.make_folder("elsewhere/new")

    def test_only_files_can_be_opened(self):
        folder = self.made()
        os.mkfifo(self.top / "one" / "pipe")
        for path in ("plans", "pipe"):
            with self.assertRaises((No, OSError)):
                folder.open(path)

    def test_emptying_a_tower_higher_than_a_path_can_be_long(self):
        folder, here = self.made(), os.getcwd()
        os.chdir(self.top / "one")
        try:
            for _ in range(1200):
                os.mkdir("deep" * 20)
                os.chdir("deep" * 20)
            os.chmod(".", 0)
        finally:
            os.chdir(here)
        folder.empty()
        self.assertEqual(os.listdir(self.top / "one"), [])
        self.assertTrue(os.path.exists("/etc/passwd"))


class Copies(InFolders):
    def test_a_copy_is_the_same(self):
        one, two = self.made(), self.folder("two")
        self.assertEqual(copy(one, two, ROOMY), [])
        self.assertEqual(
            [thing for thing in two.things()[0] if thing.kind != "folder" and thing.kind != "link"],
            [thing for thing in one.things()[0] if thing.kind != "folder" and thing.kind != "link"],
        )
        self.assertEqual(os.stat(self.top / "two" / "plans" / "deep" / "go.sh").st_mode & 0o7777, 0o700)
        self.assertEqual(os.readlink(self.top / "two" / "latest"), "/etc/passwd")

    def test_what_did_not_change_is_not_written_again(self):
        one, two, three = self.made(), self.folder("two"), self.folder("three")
        copy(one, two, ROOMY)
        (self.top / "one" / "new").write_text("new")
        script = self.top / "one" / "plans" / "deep" / "go.sh"
        before = script.stat()
        script.write_text("echo ho")  # as long as before, and with the date of before
        os.utime(script, ns=(before.st_mtime_ns, before.st_mtime_ns))
        copy(one, three, ROOMY, before=two)
        same = lambda path: os.path.samefile(self.top / "two" / path, self.top / "three" / path)  # noqa: E731
        self.assertTrue(same("diary.md"))
        self.assertFalse(same("plans/deep/go.sh"))
        self.assertEqual((self.top / "three" / "plans" / "deep" / "go.sh").read_text(), "echo ho")
        self.assertEqual((self.top / "two" / "plans" / "deep" / "go.sh").read_text(), "echo hi")

    def test_a_giant_does_not_push_the_diary_out(self):
        one, two = self.made(), self.folder("two")
        for number in range(3):
            with open(self.top / "one" / f"a-hole-{number}", "w") as file:
                file.truncate(6 * 10**6)
        self.assertEqual(copy(one, two, ROOMY), ["a-hole-1", "a-hole-2"])
        self.assertEqual((self.top / "two" / "diary.md").read_text(), "dear diary")

    def test_too_many_things(self):
        one, two = self.folder("one"), self.folder("two")
        for number in range(30):
            (self.top / "one" / f"{number:02}").mkdir()
        left = copy(one, two, Limits(10**6, 20))
        self.assertEqual((len(left), len(two.things()[0])), (10, 20))

    def test_nothing_is_kept_whose_folder_is_not(self):
        one = self.made()
        fits, left = choose(one.things()[0], Limits(10**6, 1))
        self.assertEqual([thing.path for thing in fits], ["plans"])
        self.assertIn("plans/deep/go.sh", left)


class Archives(InFolders):
    def packed(self, *entries, kind="w:gz"):
        file = io.BytesIO()
        with tarfile.open(fileobj=file, mode=kind) as archive:
            for name, sort, content in entries:
                entry = tarfile.TarInfo(name)
                entry.type, entry.size, entry.linkname = (
                    sort,
                    len(content) if sort == tarfile.REGTYPE else 0,
                    "" if sort == tarfile.REGTYPE else content,
                )
                archive.addfile(entry, io.BytesIO(content) if sort == tarfile.REGTYPE else None)
        file.seek(0)
        return file

    def test_there_and_back(self):
        one, two, file = self.made(), self.folder("two"), io.BytesIO()
        (self.top / "one" / ("long name " * 9 + ".txt")).write_text("चाय")
        pack(one, file)
        file.seek(0)
        unpack(file, two, ROOMY)
        looks = [
            [(it.path, it.kind, it.mode, it.size, it.target) for it in folder.things()[0]] for folder in (one, two)
        ]
        self.assertEqual(*looks)
        self.assertEqual((self.top / "two" / ("long name " * 9 + ".txt")).read_text(), "चाय")
        self.assertEqual(os.stat(self.top / "two" / "diary.md").st_mtime, 10**9)

    def test_archives_from_somebody_evil(self):
        plain, link = tarfile.REGTYPE, tarfile.SYMTYPE
        evil = {
            "up": self.packed(("../evil", plain, b"x")),
            "whole": self.packed((str(self.top / "evil"), plain, b"x")),
            "through a link": self.packed(("l", link, str(self.top)), ("l/evil", plain, b"x")),
            "over a link": self.packed(("l", link, str(self.top / "evil")), ("l", plain, b"x")),
            "hard link": self.packed(("h", tarfile.LNKTYPE, "/etc/passwd")),
            "device": self.packed(("d", tarfile.CHRTYPE, "")),
            "name": self.packed(("a\nb", plain, b"x")),
            "not packed": self.packed(("a", plain, b"x"), kind="w"),
            "text": io.BytesIO(b"hello"),
        }
        for name, file in evil.items():
            with self.subTest(name), self.assertRaisesRegex(No, "isn't a copy"):
                folder = self.folder(f"into {name}")
                unpack(file, folder, ROOMY)
        self.assertFalse((self.top / "evil").exists())

    def test_archives_that_are_too_much(self):
        plain = tarfile.REGTYPE
        bomb = io.BytesIO()
        with tarfile.open(fileobj=bomb, mode="w:gz") as archive:
            archive.addfile(tarfile.TarInfo("small"))
            archive.addfile(tarfile.TarInfo("x" * 3 * 10**7))
        bomb.seek(0)
        for file in (
            self.packed(("big", plain, bytes(11**7))),
            self.packed(*((str(n), plain, b"") for n in range(1001))),
            bomb,
        ):
            with self.assertRaises(Full):
                unpack(file, self.folder(f"into {id(file)}"), ROOMY)


if __name__ == "__main__":
    unittest.main()
