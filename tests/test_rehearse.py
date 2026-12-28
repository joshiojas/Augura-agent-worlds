"""The rehearsal that a world's maker runs, and the pretend AI that lives in it."""

from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
import threading
import unittest
from unittest.mock import patch

from engine_help import TINY, Room, answer
from worlds import pretend, rehearse


class Rehearse(unittest.TestCase):
    def run_it(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            code = rehearse.main([str(one) for one in args])
        return code, out.getvalue()

    def test_two_days_of_a_world(self):
        code, out = self.run_it(TINY, "--days", 2, "--zone", "Europe/Berlin")
        self.assertEqual(code, 0)
        for words in (
            "The Late Kiosk, 2 days",
            "Lena",
            "Thoughts for each day",
            "Where the money came from",
            "The money adds up.",
            "played in",
        ):
            self.assertIn(words, out)
        self.assertNotIn("DOESN'T", out)

    def test_the_same_seed_is_the_same_story(self):
        first, second, other = (
            self.run_it(TINY, "--days", 0.3, "--story", "--seed", seed)[1].rpartition("thoughts in all")[0]
            for seed in (4, 4, 5)
        )
        self.assertEqual(first, second)
        self.assertNotEqual(first, other)

    def test_with_a_real_ai_every_page_and_answer_is_printed(self):
        """The AI here is a small web server that always wants to rest. Then nobody is there any more."""
        asked = []

        class Answers(BaseHTTPRequestHandler):
            def do_POST(mine):
                asked.append(json.loads(mine.rfile.read(int(mine.headers["Content-Length"]))))
                text = answer({"op": "rest", "minutes": 5}, thought="A pretend thought.")
                found = json.dumps({"message": {"content": text}, "prompt_eval_count": 900, "eval_count": 50}).encode()
                mine.send_response(200)
                mine.send_header("Content-Length", str(len(found)))
                mine.end_headers()
                mine.wfile.write(found)

            def log_message(mine, *args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), Answers) as server:
            threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
            self.enterContext(patch.dict(os.environ, {"AW_OLLAMA": f"http://127.0.0.1:{server.server_port}"}))
            code, out = self.run_it(TINY, "--ollama", "some-model", "--looks", 4)
            server.shutdown()
        self.assertEqual((code, len(asked)), (0, 4))
        self.assertEqual(
            (asked[0]["model"], asked[0]["think"], asked[0]["format"]["type"]), ("some-model", False, "object")
        )
        for words in (
            "What you can do now",
            "A pretend thought.",
            "900 tokens read",
            "rest: ok, You did nothing",
            "The money adds up.",
        ):
            self.assertIn(words, out)
        self.assertIn("Ollama didn't answer", self.run_it(TINY, "--ollama", "some-model", "--looks", 4)[1])

    def test_a_world_with_mistakes(self):
        code, out = self.run_it(TINY / "people")
        self.assertEqual(code, 1)
        self.assertIn("This world can't be started yet:\n- ", out)


class Dice(Room):
    def test_every_answer_fits_its_shape(self):
        """So the dice are a fair stand-in for an AI that is held to the shape."""
        self.begin()
        dice = pretend.Dice(8)
        for _ in range(60):
            system, user, shape = self.page("lena")
            answer = json.loads(dice.think("lena", "", system, user, shape).text)
            self.fits(answer, shape)

    def fits(self, value, shape):
        if "anyOf" in shape:
            one = next(one for one in shape["anyOf"] if one["properties"]["op"]["enum"] == [value["op"]])
            return self.fits(value, one)
        if shape["type"] == "object":
            self.assertEqual(set(value), set(shape["required"]))
            for key, inner in shape["properties"].items():
                self.fits(value[key], inner)
        elif shape["type"] == "array":
            self.assertTrue(shape["minItems"] <= len(value) <= shape["maxItems"])
            for one in value:
                self.fits(one, shape["items"])
        elif shape["type"] == "integer":
            self.assertTrue(shape["minimum"] <= value <= shape["maximum"], (value, shape))
        else:
            self.assertIn(value, shape.get("enum", [value]))
            self.assertLessEqual(len(value), shape.get("maxLength", 1000))


if __name__ == "__main__":
    unittest.main()
