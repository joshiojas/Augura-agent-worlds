"""The one line for Windows, with the same pretend Docker. It needs a PowerShell, 5.1 or newer, on any system."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

try:
    import fcntl
except ImportError:      # Windows locks every file that is open
    fcntl = None

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCRIPT = ROOT / "install" / "worlds.ps1"
VERSION = (ROOT / "VERSION").read_text().strip()
POWERSHELL = shutil.which(os.environ.get("AW_TEST_POWERSHELL", "powershell" if os.name == "nt" else "pwsh"))
LEFT = {".env", "bin", "compose.yaml", "lock"}


@unittest.skipUnless(POWERSHELL, "there is no PowerShell here")
class PowerShell(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.home, self.bin, self.fake = (self.root / name for name in ("Zoë O'Brien", "bin", "fake"))
        for made in (self.home, self.bin, self.fake):
            made.mkdir()
        self.folder = self.home / ".augura-worlds"
        self.docker(f'"{sys.executable}" -S -E "{HERE / "fake_docker.py"}"')

    def docker(self, command: str) -> None:
        if os.name == "nt":
            (self.bin / "docker.cmd").write_text(f"@{command} %*\n")
        else:
            (self.bin / "docker").write_text(f'#!/bin/sh\nexec {command} "$@"\n')
            (self.bin / "docker").chmod(0o755)

    def around(self) -> dict[str, str]:
        # Nothing of the computer's own Docker may be found
        others = [path for path in os.environ["PATH"].split(os.pathsep) if "docker" not in path.lower()]
        around = {**os.environ, "PATH": os.pathsep.join([str(self.bin), *others]), "FAKE": str(self.fake)}
        return around | {"AW_HOME": str(self.folder), "AW_NO_OPEN": "1", "AW_WAIT": "1"}

    def run_script(self, *words: str, script: Path = SCRIPT, **env: str) -> tuple[int, str]:
        policy = ["-ExecutionPolicy", "Bypass"] if os.name == "nt" else []
        command = [POWERSHELL, "-NoProfile", *policy, "-File", str(script), *words]
        done = subprocess.run(command, env=self.around() | env, stdin=subprocess.DEVNULL, capture_output=True, timeout=180)
        return done.returncode, (done.stdout + done.stderr).decode(errors="replace").replace("\r\n", "\n")

    def works(self, *words: str, **more) -> str:
        code, said = self.run_script(*words, **more)
        self.assertEqual(0, code, said)
        return said

    def goes_wrong(self, *wrong) -> None:
        entries = [[entry[0], entry[1], entry[2] if len(entry) > 2 else 1000] for entry in wrong]
        (self.fake / "said.json").write_text(json.dumps(entries))

    def calls(self) -> list[str]:
        return (self.fake / "calls.log").read_text().splitlines()

    def setting(self, name: str) -> str | None:
        lines = (self.folder / ".env").read_bytes().decode().split("\n")
        return next((line.partition("=")[2] for line in lines if line.startswith(name + "=")), None)

    def released(self) -> Path:
        """The script of this version as a release has it: with the sums of its images."""
        file = self.root / "released.ps1"
        file.write_text(SCRIPT.read_text().replace(":$Version\"\n", "@sha256:1234\"\n"))
        return file

    def newer_script(self) -> Path:
        file = self.root / "newer.ps1"
        file.write_bytes(SCRIPT.read_bytes().replace(f"'{VERSION}'".encode(), b"'0.10.0'"))
        return file

    def test_a_whole_life(self):
        said = self.works()
        self.assertIn("http://127.0.0.1:8717/#key", said)
        self.assertGreater(said.rindex("/#key"), said.index("still on their way"), "the first may be too old by then")
        self.assertIn("Everybody has moved in", said)
        self.assertEqual(VERSION, self.setting("AW_INSTALLED"))
        self.assertNotIn(b"\r", (self.folder / ".env").read_bytes())
        self.assertFalse((self.folder / "compose.yaml").read_bytes().startswith(b"\xef\xbb\xbf"))
        self.assertEqual(LEFT, set(os.listdir(self.folder)))
        self.assertEqual({"script.ps1", "worlds.cmd"}, set(os.listdir(self.folder / "bin")))
        self.assertIn("Zoë O'Brien", self.setting("AW_COMMAND"))

        saved = self.folder / "bin" / "script.ps1"
        before = len(self.calls())
        self.assertIn("#key", self.works(script=saved))
        self.assertFalse([call for call in self.calls()[before:] if call.startswith("pull") or " up " in call])
        self.assertIn("Everybody sleeps", self.works("stop", script=saved))
        self.assertIn("doesn't answer", self.works("status", script=saved))
        self.assertIn("Everybody is awake", self.works(script=saved, AW_PORT="9100"))
        self.assertIn("A port is a number", self.run_script(AW_PORT="nine")[1])
        self.assertEqual("9100", self.setting("AW_PORT"))
        self.works("logs", "world", script=saved)

        self.works("claude", script=saved)
        self.assertEqual("on", self.setting("AW_CLAUDE"))
        self.assertIn("Zoë O'Brien", self.setting("AW_COMMAND"), "5.1 likes to read this file with other letters")
        self.works("claude", "off", script=saved)
        self.assertTrue(any(call.endswith("claude-sign-in --out") for call in self.calls()), "the sign-in stays")
        self.assertEqual("", self.setting("AW_CLAUDE"))

        self.works("remove", "--yes", script=saved)
        self.assertEqual([], os.listdir(self.home))

    def test_an_update_and_one_that_goes_wrong(self):
        self.works()
        self.goes_wrong((" up ", "something is wrong", 1))
        code, said = self.run_script(script=self.newer_script())
        self.assertEqual(1, code, said)
        self.assertIn("something is wrong", said)
        self.assertEqual(VERSION, self.setting("AW_INSTALLED"))
        self.assertEqual(LEFT, set(os.listdir(self.folder)))
        self.assertIn("This is version 0.10.0 now", self.works(script=self.newer_script()))
        self.assertEqual("0.10.0", self.setting("AW_INSTALLED"))
        self.assertEqual(LEFT, set(os.listdir(self.folder)))

    def test_the_page_while_another_window_is_still_at_work(self):
        self.works()
        with (self.folder / "lock").open("r+") as lock:
            if fcntl:
                fcntl.flock(lock, fcntl.LOCK_EX)
            said = self.works()
        self.assertIn("/#key", said)
        self.assertNotIn("Waiting", said)

    def test_build(self):
        self.goes_wrong(("^pull", "error from registry: denied"))
        code, said = self.run_script()
        self.assertEqual(1, code)
        self.assertIn("docker logout ghcr.io", said)
        self.works("--build")
        self.assertEqual("yes", self.setting("AW_BUILT"))
        self.assertEqual(3, len([call for call in self.calls() if call.startswith("build")]))

        self.assertEqual("yes", self.setting("AW_BUILT"))
        self.goes_wrong()
        self.assertIn("everybody is still there", self.works(script=self.released()))
        self.assertEqual("", self.setting("AW_BUILT"))
        self.assertIn("@sha256:1234", self.setting("AW_IMAGE_ROOMS"))

    @unittest.skipUnless(os.name == "nt", "only Windows refuses to run scripts from files")
    def test_the_command_as_a_person_types_it(self):
        self.works()
        for word, answer in (("version", VERSION), ("remove --yes", "Everything is gone")):
            command = f"& \"{self.folder / 'bin' / 'worlds'}\" {word}"
            typed = [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Restricted", "-Command", command]
            done = subprocess.run(typed, env=self.around(), stdin=subprocess.DEVNULL, capture_output=True, timeout=180)
            said = (done.stdout + done.stderr).decode(errors="replace")
            self.assertIn(answer, said)
            self.assertNotIn("cannot be found", said)

    def test_remove_after_the_folder_was_deleted_by_hand(self):
        self.works("--build")
        shutil.rmtree(self.folder)
        self.works("remove", "--yes")
        self.assertEqual({"images": [], "running": {}}, json.loads((self.fake / "has.json").read_text()))
        self.assertIn("nothing to remove", self.run_script("remove", "--yes")[1])
        self.assertIn("The line that makes one", self.run_script("stop")[1])

    def test_when_it_breaks_off_the_command_is_there(self):
        self.goes_wrong(("^pull.*/rooms", "no such host"))
        self.assertEqual(1, self.run_script()[0])
        self.assertTrue((self.folder / "bin" / "worlds.cmd").exists(), "the page has named this command already")

    def test_a_port_that_is_taken(self):
        self.goes_wrong((" up ", "Ports are not available: exposing port TCP 127.0.0.1:8717: bind: Only one usage", 1))
        self.assertIn("http://127.0.0.1:8718/#key", self.works())

    def test_without_docker(self):
        for file in self.bin.iterdir():
            file.unlink()
        code, said = self.run_script(PATH=str(self.bin))      # GitHub's Windows has a Docker beside Windows' own programs
        self.assertEqual(1, code)
        self.assertIn("Docker isn't on this computer yet", said)

    def test_what_it_says(self):
        for call, docker, words in (
            ("^version", "error during connect: the docker daemon is not running", "Docker doesn't answer"),
            ("^compose version", "'compose' is not a docker command", "no 'docker compose'"),
            ("^pull", "dial tcp: lookup ghcr.io: no such host", "Is there internet?"),
            ("^pull", "no space left on device", "The disk is full"),
            ("^pull", 'error getting credentials - err: exec: "docker-credential-desktop"', "credsStore"),
            (" up ", "something odd", "something odd"),
        ):
            with self.subTest(docker):
                self.goes_wrong((call, docker))
                code, said = self.run_script()
                self.assertEqual(1, code, said)
                self.assertIn(words, said)

    def test_a_word_it_does_not_know(self):
        self.assertEqual(2, self.run_script("dance")[0])
        self.assertIn(VERSION, self.works("version"))


if __name__ == "__main__":
    unittest.main()
