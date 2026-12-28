"""The script around Claude Code: what it tells the page, and that nothing is left after signing out."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).parents[1] / "openclaw" / "claude-sign-in"
CLAUDE = """#!/bin/sh
case "$1 $2" in
  "auth status") [ -e "$CLAUDE_CONFIG_DIR/.credentials.json" ] ;;
  "auth logout") exit 1 ;;
esac
"""


@unittest.skipUnless(shutil.which("timeout", path="/usr/bin:/bin"), "the tools of the container are missing")
class SignIn(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.claw = Path(folder.name)
        program, home = self.claw / "claude/program/node_modules/.bin", self.claw / "claude/home"
        program.mkdir(parents=True), home.mkdir()
        (program / "claude").write_text(CLAUDE)
        (program / "claude").chmod(0o755)
        (home / ".credentials.json").write_text("a token")
        # Nothing else in the PATH: a real Claude Code of whoever runs this must not be signed out.
        self.env = {"PATH": f"{program}:/usr/bin:/bin", "CLAUDE_CONFIG_DIR": str(home), "CLAUDE_CODE": "1.0.0"}

    def run_it(self, *words):
        script = SCRIPT.read_text().replace("/claw", str(self.claw))
        return subprocess.run(["sh", "-c", script, "claude-sign-in", *words], env=self.env, capture_output=True,
                              text=True, timeout=60).stdout.strip()

    def test_nothing_is_left_after_signing_out_not_even_when_nobody_can_be_told(self):
        self.assertEqual(self.run_it("--status"), "signed_in")
        self.run_it("--out")
        self.assertEqual([file.name for file in self.claw.iterdir()], ["claude.json"])
        self.assertEqual(json.loads((self.claw / "claude.json").read_text()), {"state": "missing"})
        self.assertEqual(self.run_it("--status"), "missing")


if __name__ == "__main__":
    unittest.main()
