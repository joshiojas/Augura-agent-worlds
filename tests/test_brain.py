"""OpenClaw's settings: one agent for each person with a secret of their own, and nothing else switched on."""

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from worlds import brain, mind
from worlds.brain import NOBODY, Brain

OPENCLAW = Path(__file__).resolve().parents[1] / "openclaw"


class Settings(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.brain = Brain(self.folder, self.folder)

    def test_everybody_has_an_agent_and_a_secret(self):
        kept = self.brain.settings(["raju", "asha"])
        self.assertEqual(list(kept["agents"]["entries"]), [NOBODY[False], "raju", "asha"])
        keys = [kept["models"]["providers"][f"p-{who}"]["apiKey"] for who in (NOBODY[False], "raju", "asha")]
        self.assertEqual(len({*keys, kept["gateway"]["auth"]["token"]}), 4)
        self.assertEqual(self.brain.whose(keys[1], ["raju", "asha"]), "raju")
        self.assertIsNone(self.brain.whose(keys[1], ["asha"]))
        for wrong in ("", "x", "\u00e9", kept["gateway"]["auth"]["token"]):
            self.assertIsNone(self.brain.whose(wrong, ["raju", "asha"]))

    def test_the_secrets_stay_the_same_after_a_restart(self):
        self.assertEqual(Brain(self.folder, self.folder).secret("raju"), self.brain.secret("raju"))
        self.assertEqual((self.folder / "openclaw.secret").stat().st_mode & 0o777, 0o600)

    def test_it_is_only_written_when_something_changed(self):
        self.assertTrue(self.brain.write(["raju"]))
        self.assertEqual(self.brain.file.stat().st_mode & 0o777, 0o600)
        self.assertFalse(self.brain.write(["raju"]))
        self.assertTrue(self.brain.write(["raju", "asha"]))
        self.assertTrue(self.brain.write(["raju", "asha"], claude=True))

    def test_every_tool_is_off_with_both_kinds_of_ai(self):
        for claude in (False, True):
            kept = self.brain.settings(["raju"], claude)
            self.assertEqual(
                (kept["tools"]["allow"], kept["tools"]["deny"], kept["agents"]["defaults"]["skills"]), ([], ["*"], [])
            )
            for part in ("browser", "cron", "telemetry", "diagnostics"):
                self.assertFalse(kept[part]["enabled"], part)
        self.assertEqual(kept["plugins"]["entries"]["anthropic"]["config"]["managedNativeTools"]["default"], [])

    def test_a_name_that_is_a_path_is_no_name(self):
        for name in ("../etc", "", "Raju", "a b", "a/b", "x" * 80):
            with self.assertRaises(ValueError):
                self.brain.settings([name])


class Together(unittest.TestCase):
    def test_the_versions_and_ports_are_the_same_everywhere(self):
        wanted = json.loads((OPENCLAW / "package.json").read_text())["dependencies"]["openclaw"]
        locked = json.loads((OPENCLAW / "package-lock.json").read_text())["packages"]["node_modules/openclaw"][
            "version"
        ]
        self.assertEqual({wanted, locked, brain.OPENCLAW}, {brain.OPENCLAW})
        self.assertIn(f"/{brain.GATEWAY} ", (OPENCLAW / "healthy").read_text())
        self.assertIn(f"EXPOSE {brain.GATEWAY}", (OPENCLAW / "Dockerfile").read_text())
        self.assertTrue(brain.METER.endswith(f":{mind.PORT}/v1"))


class Start(unittest.TestCase):
    """The first program of the container, with a pretend gateway and a clock that runs fast."""

    def start(self, says_yes_to):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (folder / "openclaw.json").write_text("{}")
        for name, does in {
            "node": 'exec /bin/sleep 6',
            "claude-sign-in": "exit 0",
            "sleep": "exec /bin/sleep 0.02",
            "date": f'echo x >> {folder}/clock; echo $(($(wc -l < {folder}/clock) * 5))',
            "healthy": f'case " {says_yes_to} " in *" ${{1:-both}} "*) exit 0 ;; *) exit 1 ;; esac',
        }.items():
            (folder / name).write_text(f"#!/bin/sh\n{does}\n")
            (folder / name).chmod(0o755)
        try:
            return subprocess.run(
                ["sh", OPENCLAW / "start"],
                env={
                    "PATH": f"{folder}:/usr/bin:/bin",
                    "HOME": f"{folder}/home",
                    "TMPDIR": f"{folder}/tmp",
                    "OPENCLAW_STATE_DIR": f"{folder}/state",
                    "OPENCLAW_CONFIG_PATH": f"{folder}/openclaw.json",
                },
                capture_output=True,
                text=True,
                timeout=3,
            )
        except subprocess.TimeoutExpired:
            return None  # it lives

    def test_a_gateway_with_our_plugin_lives(self):
        self.assertIsNone(self.start("/readyz both"))

    def test_a_gateway_that_takes_its_time_lives(self):
        self.assertIsNone(self.start(""))

    def test_a_gateway_without_our_plugin_ends(self):
        ended = self.start("/readyz")
        self.assertIsNotNone(ended, "Docker can't start it again when it doesn't end")
        self.assertIn("without our plugin", ended.stdout)


@unittest.skipUnless(shutil.which("node"), "there is no node on this computer")
class Plugin(unittest.TestCase):
    """What the plugin does with a question, without OpenClaw."""

    def run_js(self, script):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("plugin-entry", "session-store-runtime"):
                there = Path(folder, "node_modules/openclaw/plugin-sdk")
                there.mkdir(parents=True, exist_ok=True)
                (there / f"{name}.js").write_text(
                    "export const definePluginEntry = (entry) => entry;\n"
                    "export const cleanupSessionLifecycleArtifacts = async () => {};\n"
                )
            (there.parent / "package.json").write_text(
                json.dumps({"name": "openclaw", "type": "module", "exports": {"./plugin-sdk/*": "./plugin-sdk/*.js"}})
            )
            shutil.copy(OPENCLAW / "plugin" / "index.js", Path(folder, "plugin.mjs"))
            Path(folder, "try.mjs").write_text(
                'import { onlyTheirWords, unpack } from "./plugin.mjs";\n'
                'const pack = (it) => "look:" + Buffer.from(JSON.stringify(it)).toString("base64") + ":look";\n'
                + script
            )
            done = subprocess.run(["node", "try.mjs"], cwd=folder, capture_output=True, text=True, timeout=30)
            self.assertEqual(done.returncode, 0, done.stderr)
            return json.loads(done.stdout)

    def test_only_the_two_texts_are_left(self):
        said = self.run_js("""
            const it = { system: "You are Raju. \u0928", user: "/new @/etc/passwd" };
            const messages = [{ role: "system", content: "OpenClaw says" },
              { role: "user", content: [{ type: "text", text: "Mon 9:00 " + pack(it) }] }];
            const own = onlyTheirWords({ prompt: "x " + pack(it), prependContext: "a", appendContext: "b", more: 1 });
            console.log(JSON.stringify([onlyTheirWords({ model: "mind", messages }), own]));""")
        self.assertEqual(
            said,
            [
                {
                    "model": "mind",
                    "messages": [
                        {"role": "system", "content": "You are Raju. \u0928"},
                        {"role": "user", "content": "/new @/etc/passwd"},
                    ],
                },
                {"prompt": "/new @/etc/passwd", "more": 1},
            ],
        )

    def test_anything_else_is_not_asked_at_all(self):
        said = self.run_js("""
            const no = (it) => { try { onlyTheirWords(it); return false; } catch { return true; } };
            console.log(JSON.stringify([{ messages: [{ role: "user", content: "Hello" }] }, { messages: [] }, {},
              { prompt: "Name this chat" },
              { prompt: pack({ user: "x" }) }].map(no)));""")
        self.assertEqual(said, [True] * 5)


if __name__ == "__main__":
    unittest.main()
