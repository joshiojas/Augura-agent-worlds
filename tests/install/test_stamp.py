"""The files of a release: every image by its sum, and nothing else changed."""

import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SUMS = {program: "sha256:" + letter * 64 for program, letter in (("world", "a"), ("openclaw", "b"), ("rooms", "c"))}


class Stamp(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name) / "dist"

    def stamp(self, **changed) -> subprocess.CompletedProcess:
        command = [sys.executable, str(ROOT / "install" / "stamp.py")]
        for name, value in ({"out": self.out} | SUMS | changed).items():
            command += [f"--{name}", str(value)]
        return subprocess.run(command, capture_output=True, text=True)

    def test_every_image_by_its_sum(self):
        done = self.stamp(version="0.3.0")
        self.assertEqual(0, done.returncode, done.stderr)
        for name in ("worlds.sh", "worlds.ps1"):
            new = (self.out / name).read_text()
            for program, sum_ in SUMS.items():
                self.assertEqual(1, new.count(f"ghcr.io/joshiojas/augura-agent-worlds/{program}@{sum_}"), name)
            before = (ROOT / "install" / name).read_text().splitlines()
            after = new.splitlines()
            self.assertEqual(len(before), len(after))
            self.assertLessEqual(sum(one != other for one, other in zip(before, after)), 5)
            self.assertEqual(before[-1], after[-1])

    def test_the_list_of_sums_is_right(self):
        self.stamp()
        for line in (self.out / "SHA256SUMS").read_text().splitlines():
            found, name = line.split("  ")
            self.assertEqual(hashlib.sha256((self.out / name).read_bytes()).hexdigest(), found)

    def test_a_broken_sum_is_refused(self):
        self.assertNotEqual(0, self.stamp(world="sha256:abc").returncode)
        self.assertNotEqual(0, self.stamp(world="").returncode)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
