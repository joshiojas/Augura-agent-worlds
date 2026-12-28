"""What somebody chose stays apart for each kind of AI, a key that is forgotten is gone, and the log is plain."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest

import worlds
from worlds.settings import LIMITS, Settings


class TheSettings(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def test_limits_for_a_free_ai_never_count_for_a_key(self):
        settings, wide = Settings(self.folder), {"thoughts_a_day": 1_000_000, "tokens_a_day": None, "pace": "calm"}
        settings.put(ai={"kind": "ollama", "provider": None, "model": "m"})
        settings.put(limits=wide)
        self.assertEqual(settings.limits, wide)
        settings.put(ai={"kind": "key", "provider": "openai", "model": "m"})
        self.assertEqual(settings.limits, LIMITS["key"])
        settings.put(limits=LIMITS["claude"])
        settings.put(ai={"kind": "ollama", "provider": None, "model": "m"})
        self.assertEqual(Settings(self.folder).limits, wide)

    def test_a_forgotten_key_is_in_no_file(self):
        (self.folder / "keys.json").write_text('{"openai": "sk-the-old-one"')          # broken
        with contextlib.redirect_stdout(io.StringIO()):
            settings = Settings(self.folder)
        settings.keep_key("openai", "sk-the-new-one")
        settings.keep_key("openai", None)
        for file in self.folder.iterdir():
            self.assertNotIn("sk-", file.read_text(), file.name)

    def test_the_log_is_one_plain_line(self):
        with contextlib.redirect_stdout(io.StringIO()) as said:
            worlds.log("chai\n2026 a second line\x1b]0;title\x07\x1b[2J\u202eback\u2028\x9b1m अच्छा")
        self.assertEqual(said.getvalue().count("\n"), 1)
        self.assertTrue(said.getvalue().strip("\n").isprintable())
        self.assertIn("अच्छा", said.getvalue())


if __name__ == "__main__":
    unittest.main()
