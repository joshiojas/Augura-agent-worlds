"""The one line with a pretend Docker: what it does, and what it says when something is missing.

It runs in sh and bash. AW_TEST_SHELLS names others: AW_TEST_SHELLS="dash,bash --posix,zsh --emulate sh"
"""

import json
import os
import pty
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCRIPT = ROOT / "install" / "worlds.sh"
VERSION = (ROOT / "VERSION").read_text().strip()
SHELLS = [
    shell.split()
    for shell in os.environ.get("AW_TEST_SHELLS", "sh,bash").split(",")
    if shutil.which(shell.split()[0])
]
# Everything the script may use besides Docker. All of it is on a fresh Mac
TOOLS = "cat chmod cp cut date dirname grep head id mkdir mv rm rmdir sed sh sort tail tr".split()

# What lies in the one folder when nothing is going on
FILES = {".env", "bin", "compose.yaml"}


class World:
    """A computer with one folder, a few tools and a pretend Docker."""

    def __init__(self, test: unittest.TestCase, shell: list[str]):
        folder = tempfile.TemporaryDirectory()
        test.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.home, self.bin, self.fake = (self.root / name for name in ("Zoë O'Brien", "bin", "fake"))
        for made in (self.home, self.bin, self.fake):
            made.mkdir()
        self.shell = [shutil.which(shell[0]), *shell[1:]]
        self.folder = self.home / ".augura-worlds"
        for tool in TOOLS:
            (self.bin / tool).symlink_to(shutil.which(tool, path="/usr/bin:/bin"))   # the system's, not somebody's own
        self.program("docker", f'exec "{sys.executable}" -S -E "{HERE / "fake_docker.py"}" "$@"')
        self.program("curl", "exit 7")
        self.program("sleep", "exit 0")
        self.system("Linux")
        self.env = {"HOME": str(self.home), "PATH": str(self.bin), "FAKE": str(self.fake), "SHELL": "/bin/zsh",
                    "AW_NO_OPEN": "1", "AW_WAIT": "2"}

    def program(self, name: str, text: str) -> None:
        file = self.bin / name
        file.unlink(missing_ok=True)
        file.write_text(f"#!/bin/sh\n{text}\n")
        file.chmod(0o755)

    def system(self, name: str, release: str = "1") -> None:
        self.program("uname", f'case "$1" in -r) echo {release} ;; -m) echo arm64 ;; *) echo {name} ;; esac')

    def docker_first(self, text: str) -> None:
        """What happens before the pretend Docker gets the call."""
        self.program("docker", text + "\n" + (self.bin / "docker").read_text().split("\n", 1)[1])

    def fetches(self, word: str, file: Path) -> None:
        """An internet with one file in it, for addresses with this word."""
        save = f'for last; do :; done; cat "{file}" > "$last"'
        self.program("curl", f'case "$*" in *{word}*) {save} ;; *) exit 7 ;; esac')

    def goes_wrong(self, *wrong) -> None:
        """Each is (pattern of the call, what Docker says) or with how many times it happens."""
        entries = [[entry[0], entry[1], entry[2] if len(entry) > 2 else 1000] for entry in wrong]
        (self.fake / "said.json").write_text(json.dumps(entries))

    def run(self, *words: str, script: Path = SCRIPT, stdin: bytes | None = None, **env: str) -> tuple[int, str]:
        command = [*self.shell, *(["-s", "--"] if stdin else [str(script)]), *words]
        done = subprocess.run(command, env={**self.env, **env}, input=stdin or b"", capture_output=True, timeout=60,
                              start_new_session=True)      # without the terminal somebody runs these tests in
        return done.returncode, (done.stdout + done.stderr).decode()

    def in_a_window(self, *words: str) -> tuple[int, str]:
        ours, theirs = pty.openpty()
        done = subprocess.run([*self.shell, str(SCRIPT), *words], env=self.env, stdin=theirs, capture_output=True, timeout=60)
        for end in (ours, theirs):
            os.close(end)
        return done.returncode, (done.stdout + done.stderr).decode()

    def calls(self) -> list[str]:
        log = self.fake / "calls.log"
        return log.read_text().splitlines() if log.exists() else []

    def setting(self, name: str) -> str | None:
        found = re.findall(rf"(?m)^{name}=(.*)$", (self.folder / ".env").read_text())
        return found[-1] if found else None

    def newer_script(self, version: str) -> Path:
        file = self.root / f"worlds-{version}.sh"
        file.write_text(SCRIPT.read_text().replace(f"\nVERSION={VERSION}\n", f"\nVERSION={version}\n"))
        return file

    def release(self) -> Path:
        """The script of this version as a release has it: with the sums of its images."""
        file = self.root / "released.sh"
        file.write_text(re.sub(r"(?m)^(WORLD|OPENCLAW|ROOMS)=(.*):\$VERSION$", r"\1=\2@sha256:1234", SCRIPT.read_text()))
        return file


class InEveryShell(unittest.TestCase):
    def each(self):
        for shell in SHELLS:
            with self.subTest(shell=" ".join(shell)):
                yield World(self, shell)


class What(InEveryShell):
    def test_the_first_time(self):
        for world in self.each():
            code, said = world.run()
            self.assertEqual(0, code, said)
            self.assertIn("http://127.0.0.1:8717/#key", said)
            self.assertIn("~/.augura-worlds/bin/worlds stop", said)
            self.assertEqual(VERSION, world.setting("AW_INSTALLED"))
            self.assertEqual("~/.augura-worlds/bin/worlds", world.setting("AW_COMMAND"))
            self.assertEqual(FILES, set(os.listdir(world.folder)))
            self.assertEqual(SCRIPT.read_text(), (world.folder / "bin" / "worlds").read_text())
            self.assertEqual([".augura-worlds"], os.listdir(world.home), "it writes to one folder only")
            for file in (world.folder, world.folder / ".env"):
                self.assertEqual(0, file.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO), "others can read it")

    def test_the_line_that_makes_the_command_short(self):
        for world in self.each():
            line = next(line for line in world.run()[1].splitlines() if ".zshrc" in line)
            subprocess.run([*world.shell, "-c", f"{line}; worlds version > said"], env=world.env, cwd=world.home, check=True)
            self.assertEqual(VERSION, (world.home / "said").read_text().strip())

    def test_the_page_opens_before_the_large_programs_are_fetched(self):
        for world in self.each():
            world.run()
            calls = world.calls()
            link = next(n for n, call in enumerate(calls) if call.endswith("worlds link"))
            large = next(n for n, call in enumerate(calls) if call.startswith("pull") and "/openclaw" in call)
            self.assertLess(link, large)

    def test_a_link_that_is_still_good_stands_at_the_end(self):
        """Building takes minutes, and the first link is good for ten."""
        for world in self.each():
            said = world.run()[1]
            self.assertEqual(2, said.count("/#key"), said)
            self.assertGreater(said.rindex("/#key"), said.index("still on their way"))
            self.assertEqual(1, world.run()[1].count("/#key"))

    def test_the_page_while_another_window_is_still_at_work(self):
        for world in self.each():
            world.run()
            (world.folder / "lock").write_text(f"{os.getpid()}\n")
            code, said = world.run()
            self.assertEqual(0, code, said)
            self.assertIn("/#key", said)
            self.assertNotIn("Waiting", said)
            self.assertTrue((world.folder / "lock").exists(), "it belongs to the other one")

    def test_the_second_time_nothing_is_fetched_or_started(self):
        for world in self.each():
            world.run()
            before = len(world.calls())
            code, said = world.run(script=world.folder / "bin" / "worlds")
            self.assertEqual(0, code, said)
            self.assertIn("http://127.0.0.1:8717/#key", said)
            after = world.calls()[before:]
            self.assertFalse([call for call in after if re.search(r"^pull| up | run ", call)], after)

    def test_stop_status_logs_and_again(self):
        for world in self.each():
            world.run()
            self.assertIn("Everybody sleeps", world.run("stop")[1])
            self.assertIn("doesn't answer", world.run("status")[1])
            self.assertEqual(0, world.run("logs", "world")[0])
            self.assertIn("Everybody is awake", world.run()[1])
            self.assertIn("The page answers", world.run("status")[1])

    def test_a_wish_stays(self):
        for world in self.each():
            world.run(AW_PORT="9100")
            self.assertIn(":9100/", world.run()[1])
            code, said = world.run(AW_OLLAMA="http://other-computer:11434")
            self.assertEqual("http://other-computer:11434", world.setting("AW_OLLAMA"))
            self.assertIn(":9100/", said)
            for wrong in ("nine", "0", "-1", "70000", "99999999999999999999"):
                code, said = world.run(AW_PORT=wrong)
                self.assertEqual(1, code)
                self.assertIn("A port is a number", said)
                self.assertNotIn("integer", said)
            self.assertEqual("9100", world.setting("AW_PORT"))

    def test_a_port_that_is_taken(self):
        for world in self.each():
            world.goes_wrong((" up ", "listen tcp 127.0.0.1:8717: bind: address already in use", 2))
            code, said = world.run()
            self.assertEqual(0, code, said)
            self.assertIn("http://127.0.0.1:8719/#key", said)

    def test_claude_and_back(self):
        for world in self.each():
            world.run()
            out = 'networks: [front, think]\n    volumes: ["claw:/claw"]'
            self.assertNotIn(out, (world.folder / "compose.yaml").read_text())
            code, said = world.run("claude")
            self.assertIn("I need a terminal window", said)
            self.assertNotEqual("on", world.setting("AW_CLAUDE"), "OpenClaw has the internet, and nobody could sign in")
            code, said = world.in_a_window("claude")
            self.assertEqual(0, code, said)
            self.assertIn(out, (world.folder / "compose.yaml").read_text())
            self.assertEqual("on", world.setting("AW_CLAUDE"))
            self.assertEqual(0, world.run("claude", "off")[0])
            self.assertTrue(any(call.endswith("claude-sign-in --out") for call in world.calls()), "the sign-in stays")
            self.assertEqual("", world.setting("AW_CLAUDE"))

    def test_remove(self):
        for world in self.each():
            world.run()
            code, said = world.run("remove", "--yes", script=world.folder / "bin" / "worlds")
            self.assertEqual(0, code, said)
            self.assertEqual([], os.listdir(world.home))
            self.assertEqual({"images": [], "running": {}}, json.loads((world.fake / "has.json").read_text()))

    def test_remove_after_the_folder_was_deleted_by_hand(self):
        for world in self.each():
            world.run("--build")      # nobody else knows the names of these programs
            shutil.rmtree(world.folder)
            code, said = world.run("remove", "--yes")
            self.assertEqual(0, code, said)
            self.assertEqual({"images": [], "running": {}}, json.loads((world.fake / "has.json").read_text()))
            self.assertFalse(world.folder.exists())
            self.assertIn("nothing to remove", world.run("remove", "--yes")[1])
            self.assertNotIn(".augura-worlds/bin", world.run("stop")[1], "this command went away too")

    def test_remove_leaves_what_is_not_its_own(self):
        for world in self.each():
            world.run()
            for name in (".env.mine", "letter.txt", "bin/tool"):
                (world.folder / name).touch()
            self.assertEqual(0, world.run("remove", "--yes")[0])
            self.assertEqual({".env.mine", "letter.txt", "bin"}, set(os.listdir(world.folder)))

    def test_remove_asks_first(self):
        for world in self.each():
            world.run()
            code, said = world.run("remove")
            self.assertEqual(1, code)
            self.assertIn("Nothing was deleted", said)
            self.assertTrue(world.folder.exists())

    def test_help_and_a_word_it_does_not_know(self):
        for world in self.each():
            code, said = world.run("help")
            self.assertEqual(0, code)
            for command in ("stop", "status", "logs", "update", "claude", "remove"):
                self.assertIn(f"worlds {command} ", said)
            self.assertEqual(2, world.run("dance")[0])
            self.assertEqual([], world.calls())

    def test_an_old_lock_is_taken_over(self):
        for world in self.each():
            world.folder.mkdir()
            (world.folder / "lock").write_text("999999\n")
            self.assertEqual(0, world.run()[0])
            self.assertFalse((world.folder / "lock").exists())


class Update(InEveryShell):
    def test_a_newer_script_moves_the_world_over(self):
        for world in self.each():
            world.run()
            code, said = world.run(script=world.newer_script("0.10.0"))
            self.assertEqual(0, code, said)
            self.assertIn("This is version 0.10.0 now", said)
            self.assertEqual("0.10.0", world.setting("AW_INSTALLED"))
            self.assertIn("VERSION=0.10.0", (world.folder / "bin" / "worlds").read_text())
            self.assertEqual(FILES, set(os.listdir(world.folder)))
            self.assertTrue(any(call.startswith("volume rm") and "_before" in call for call in world.calls()))

    def test_an_older_script_changes_nothing(self):
        for world in self.each():
            world.run(script=world.newer_script("0.10.0"))
            world.run(script=world.newer_script("0.9.3"))
            self.assertEqual("0.10.0", world.setting("AW_INSTALLED"))

    def test_when_the_new_one_does_not_come(self):
        cases = {
            "fetching": (r"^pull.*/openclaw:0.10", "no such host"),
            "the list": (r"^run .*compose", "exec format error"),
            "the copy": (r"^run .*/copy", "no space left on device"),
            "starting": (r" up ", "something is wrong", 1),
        }
        for name, wrong in cases.items():
            for world in self.each():
                world.run()
                was = (world.folder / ".env").read_text()
                world.goes_wrong(wrong)
                code, said = world.run(script=world.newer_script("0.10.0"))
                self.assertEqual(1, code, name + said)
                self.assertEqual(was, (world.folder / ".env").read_text(), name)
                self.assertIn(f"VERSION={VERSION}\n", (world.folder / "bin" / "worlds").read_text(), name)
                self.assertEqual(FILES, set(os.listdir(world.folder)), name)
                running = json.loads((world.fake / "has.json").read_text())["running"]
                self.assertTrue(running and all("0.10.0" not in image for image in running.values()), name)

    def test_one_that_was_cut_off_is_finished(self):
        for world in self.each():
            world.run()
            for name in (".env", "compose.yaml"):
                shutil.copy(world.folder / name, world.folder / f"{name}.before")
            code, said = world.run()
            self.assertIn("was cut off", said)
            self.assertEqual(0, code, said)
            self.assertEqual(FILES, set(os.listdir(world.folder)))

    def test_without_internet(self):
        for world in self.each():
            world.run()
            code, said = world.run("update")
            self.assertEqual(1, code)
            self.assertIn("Is there internet?", said)
            world.program("curl", "exit 22")
            code, said = world.run("update")
            self.assertEqual(1, code)
            self.assertIn("no newer version", said)
            self.assertNotIn("internet", said)

    def test_update_fetches_the_newest_script_and_lets_it_work(self):
        for world in self.each():
            world.run()
            newer = world.newer_script("0.10.0")
            world.fetches("latest", newer)
            code, said = world.run("update", script=world.folder / "bin" / "worlds")
            self.assertEqual(0, code, said)
            self.assertEqual("0.10.0", world.setting("AW_INSTALLED"))
            self.assertEqual(["worlds"], os.listdir(world.folder / "bin"))
            self.assertIn("newest version, 0.10.0", world.run("update", script=world.folder / "bin" / "worlds")[1])
            newer.write_text(newer.read_text()[:9000])
            self.assertIn("Only a part", world.run("update", script=world.folder / "bin" / "worlds")[1])


class Built(InEveryShell):
    def test_build_makes_three_images_and_fetches_none(self):
        for world in self.each():
            code, said = world.run("--build")
            self.assertEqual(0, code, said)
            self.assertEqual(3, len([call for call in world.calls() if call.startswith("build")]))
            self.assertFalse([call for call in world.calls() if "pull" in call])
            self.assertEqual("yes", world.setting("AW_BUILT"))
            code, said = world.run("update")
            self.assertIn("You built yours yourself", said)
            self.assertIn("docker builder prune", world.run("remove", "--yes")[1])

    def test_a_release_takes_over_what_was_built(self):
        for world in self.each():
            world.run("--build")
            self.assertEqual("yes", world.setting("AW_BUILT"))
            world.run(script=world.folder / "bin" / "worlds")
            self.assertEqual("yes", world.setting("AW_BUILT"), "the saved command goes on with what was built")
            world.fetches("latest", world.release())
            code, said = world.run("update")
            self.assertEqual(0, code, said)
            self.assertIn("everybody is still there", said)
            self.assertEqual("", world.setting("AW_BUILT"))
            self.assertIn("@sha256:1234", world.setting("AW_IMAGE_ROOMS"))
            self.assertIn("You have the newest version", world.run("update")[1])

    def test_after_fetching_was_refused(self):
        for world in self.each():
            world.goes_wrong((r"^pull", "error from registry: denied"))
            self.assertEqual(1, world.run()[0])
            code, said = world.run("--build")
            self.assertEqual(0, code, said)
            self.assertIn("Everybody has moved in", said)

    def test_only_with_the_files_of_the_project(self):
        for world in self.each():
            alone = world.root / "alone" / "worlds.sh"
            alone.parent.mkdir()
            shutil.copy(SCRIPT, alone)
            code, said = world.run("--build", script=alone)
            self.assertEqual(1, code)
            self.assertIn("needs the files of the project", said)


class Missing(InEveryShell):
    """What it says when something isn't there. Each sentence names the thing and the next step."""

    def says(self, world: World, *words: str, code: int = 1, **env) -> str:
        got, said = world.run(**env)
        self.assertEqual(code, got, said)
        for word in words:
            self.assertIn(word, said)
        self.assertNotRegex(said, r"line \d+:|parameter not set|syntax error")
        return said

    def test_no_docker(self):
        for system, words in (("Darwin", "Docker Desktop at"), ("Linux", "usermod -aG docker")):
            for world in self.each():
                world.system(system)
                (world.bin / "docker").unlink()
                self.says(world, "Docker isn't on this", words, "type the same line again")
                self.assertFalse(world.folder.exists())

    def test_no_docker_in_windows_linux(self):
        for world in self.each():
            world.system("Linux", "5.15.0-microsoft-standard-WSL2")
            (world.bin / "docker").unlink()
            self.says(world, "WSL integration")

    def test_docker_sleeps_on_a_mac_and_is_started(self):
        for world in self.each():
            world.system("Darwin")
            world.program("open", f'echo "open $*" >> "{world.fake}/calls.log"')
            world.program("sysctl", "case $2 in hw.memsize) echo 25769803776 ;; *) echo Apple M4 Pro ;; esac")
            world.goes_wrong((r"^version", "Cannot connect to the Docker daemon", 2))
            self.says(world, "isn't running. Starting it", "#key", code=0, FAKE_SYSTEM="Docker Desktop")
            self.assertIn("open -a Docker", world.calls())
            self.assertEqual(("24", "Apple M4 Pro"), (world.setting("AW_MEMORY_GB"), world.setting("AW_CHIP")))
            self.assertNotIn("  way:", (world.folder / "compose.yaml").read_text())

    def test_no_rights_on_a_mac_means_it_was_never_opened(self):
        for world in self.each():
            world.system("Darwin")
            world.program("open", f'echo "open $*" >> "{world.fake}/calls.log"')
            world.goes_wrong((r"^version", "permission denied while trying to connect to the docker API", 1))
            self.assertNotIn("usermod", self.says(world, "Starting it", code=0))
            self.assertIn("open -a Docker", world.calls())

    def test_a_folder_of_somebody_else(self):
        for world in self.each():
            world.folder.write_text("a file in its place")
            self.says(world, "I can't write into the folder")
            world.folder.unlink()
            if os.geteuid() != 0:      # root may write everywhere
                world.folder.mkdir(0o500)
                self.assertNotIn("Another 'worlds'", self.says(world, "sudo chown -R", str(world.folder)))

    def test_a_terminal_that_wants_programs_for_intel(self):
        for world in self.each():
            world.docker_first('[ -z "${DOCKER_DEFAULT_PLATFORM:-}" ] || { echo "the wrong processor"; exit 1; }')
            self.says(world, "Everybody has moved in", code=0, DOCKER_DEFAULT_PLATFORM="linux/amd64")

    def test_docker_never_wakes_up(self):
        for world in self.each():
            world.system("Darwin")
            world.program("open", "exit 0")
            world.goes_wrong((r"^version", "Cannot connect to the Docker daemon"))
            self.says(world, "Docker doesn't answer", "Cannot connect")

    def test_docker_sleeps_on_linux(self):
        for world in self.each():
            world.goes_wrong((r"^(version|desktop)", "Cannot connect to the Docker daemon"))
            self.says(world, "sudo systemctl enable --now docker")

    def test_no_rights(self):
        for world in self.each():
            world.goes_wrong((r"^version", "permission denied while trying to connect to the Docker daemon socket"))
            self.says(world, "may not use it yet", "sudo usermod -aG docker")

    def test_docker_too_old(self):
        for world in self.each():
            world.docker_first('if [ "$1" = version ]; then echo 27.5.1; exit 0; fi')
            self.says(world, "Your Docker is version 27.5.1", "28 or newer")

    def test_podman(self):
        for world in self.each():
            self.says(world, "This is Podman", FAKE_ENGINE="Podman Engine Conmon ")
            world.docker_first('if [ "$1" = --version ]; then echo podman version 5.8.9; exit 0; fi')
            world.goes_wrong((r"^version", "Cannot connect to Podman"))
            self.assertNotIn("Starting it", self.says(world, "This is Podman"))

    def test_no_compose(self):
        for world in self.each():
            world.goes_wrong((r"^compose version", "docker: 'compose' is not a docker command."))
            self.says(world, "docker-compose-plugin")
            world.system("Darwin")
            self.assertNotIn("linux", self.says(world, "open it once", "brew install docker-compose"))

    def test_fetching_goes_wrong(self):
        for docker, words in {
            "dial tcp: lookup ghcr.io: no such host": "Is there internet?",
            "failed to register layer: no space left on device": "The disk is full",
            "error from registry: denied": "docker logout ghcr.io",
            'error getting credentials - err: exec: "docker-credential-desktop": not found': "credsStore",
            "tls: failed to verify certificate: x509: certificate signed by unknown authority": "signs for itself",
            "no matching manifest for linux/riscv64 in the manifest list entries": "amd64 and arm64 only",
        }.items():
            for world in self.each():
                world.goes_wrong((r"^pull", docker))
                self.says(world, words)

    def test_the_large_programs_do_not_come_and_next_time_they_do(self):
        for world in self.each():
            world.goes_wrong((r"^pull.*/rooms", "no such host", 1))
            self.says(world, "#key", "Is there internet?", "on where it stopped")
            self.assertTrue((world.folder / "bin" / "worlds").exists(), "the page has named this command already")
            self.assertEqual(0, world.run()[0])

    def test_disk_full_at_the_start(self):
        for world in self.each():
            world.goes_wrong((r" up ", "write /var/lib/docker: no space left on device"))
            self.says(world, "The disk is full", "Nothing of your world is lost")

    def test_it_does_not_start(self):
        for world in self.each():
            world.goes_wrong((r" up ", "OCI runtime create failed: something odd"))
            self.says(world, "It didn't start", "something odd")

    def test_no_world_yet(self):
        for world in self.each():
            for command in ("stop", "status", "logs", "update", "claude"):
                code, said = world.run(command)
                self.assertEqual(1, code)
                self.assertIn("There is no world here. The line that makes one", said)


class TheText(unittest.TestCase):
    def test_half_a_download_does_nothing(self):
        lines = SCRIPT.read_bytes().splitlines(keepends=True)
        for shell in SHELLS:
            for end in range(20, len(lines) - 1, 37):
                world = World(self, shell)
                world.run(stdin=b"".join(lines[:end]) + lines[end][: len(lines[end]) // 2])
                self.assertEqual([], world.calls(), f"{shell} {end}")
                self.assertEqual([], os.listdir(world.home))

    def test_through_a_pipe(self):
        for shell in SHELLS:
            with self.subTest(shell):
                world = World(self, shell)
                world.fetches(f"v{VERSION}", SCRIPT)
                code, said = world.run(stdin=SCRIPT.read_bytes())
                self.assertEqual(0, code, said)
                self.assertEqual(SCRIPT.read_text(), (world.folder / "bin" / "worlds").read_text())

    def test_one_version_everywhere(self):
        self.assertIn(f"\nVERSION={VERSION}\n", SCRIPT.read_text())
        self.assertIn(f"\n$Version = '{VERSION}'\n", SCRIPT.with_suffix(".ps1").read_text())

    def test_letters_every_computer_reads(self):
        for file in (SCRIPT, SCRIPT.with_suffix(".ps1")):
            text = file.read_bytes().decode("ascii")
            self.assertNotIn("\r", text)
            self.assertLessEqual(max(map(len, text.splitlines())), 120)

    def test_both_scripts_know_the_same_commands(self):
        for file in (SCRIPT, SCRIPT.with_suffix(".ps1")):
            head = file.read_text().split("It needs Docker")[0]
            commands = re.findall(r"(?m)^\W+worlds (\w+) +\S", head)
            self.assertEqual("stop status logs update claude remove help".split(), commands)


if __name__ == "__main__":
    unittest.main()
