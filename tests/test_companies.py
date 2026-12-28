"""Asking a company for its models, and never repeating a word of what it says about a key."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import unittest

from worlds import companies

KEY = "sk-pretend-0123456789abcdef"


class Company(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, answers):
        """answers: {path without its question: (status, message)}"""
        super().__init__(("127.0.0.1", 0), Answers)
        self.answers, self.asked = answers, []
        threading.Thread(target=self.serve_forever, args=(0.05,), daemon=True).start()

    def row(self, speaks, **more):
        return {
            "id": "x",
            "name": "Example",
            "address": f"http://127.0.0.1:{self.server_address[1]}",
            "speaks": speaks,
            "suggested": "small-2",
            **more,
        }


class Suggested(unittest.TestCase):
    def test_a_name_that_got_old(self):
        """models.yaml names one. When the company doesn't have it any more, the newest small one takes its place."""
        for ids, one in (
            (["big-9", "claude-haiku-9", "claude-haiku-5-5"], "claude-haiku-5-5"),
            (["claude-grand-7", "claude-haiku-9", "claude-haiku-8"], "claude-haiku-9"),
            (["gpt-9", "gpt-9-flash", "gpt-9-mini", "gpt-8-nano"], "gpt-8-nano"),
            (["gemini-9-pro", "gemini-9-flash"], "gemini-9-flash"),
            (["minimal-1", "big-2"], "minimal-1"),
            ([], "claude-haiku-5-5"),
        ):
            self.assertEqual(companies.suggested({"suggested": "claude-haiku-5-5"}, ids), one)


class Answers(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.asked.append((self.path, dict(self.headers)))
        status, message = self.server.answers.get(self.path.split("?")[0], (404, {}))
        data = json.dumps(message).encode()
        self.send_response(status)
        if status == 302:
            self.send_header("location", message)
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Listing(unittest.TestCase):
    def company(self, **answers):
        server = Company({"/" + path.replace("__", "/"): answer for path, answer in answers.items()})
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)                # the last one goes first
        return server

    def test_the_three_ways_to_ask(self):
        one = self.company(
            v1__models=(
                200,
                {
                    "data": [
                        {"id": "large-1", "created": 1},
                        {"id": "small-2", "created": 2, "name": "Small 2"},
                        {"id": "large-3", "created": 3},
                        {"id": "text-embedding-9", "created": 9},
                        {"id": "large-image-1"},
                    ]
                },
            )
        )
        self.assertEqual(
            [row["id"] for row in companies.models(one.row("openai"), KEY)], ["small-2", "large-3", "large-1"]
        )
        self.assertEqual(one.asked[0][1]["Authorization"], f"Bearer {KEY}")
        two = self.company(
            v1__models=(200, {"data": [{"id": "a-1", "created_at": "2026-01-01", "display_name": "A One"}]})
        )
        self.assertEqual(companies.models(two.row("anthropic"), KEY), [{"id": "a-1", "name": "A One"}])
        self.assertEqual(two.asked[0][1]["X-Api-Key"], KEY)
        three = self.company(v1beta__models=(200, {"models": [
            {"name": "models/gemini-9-flash", "displayName": "Nine", "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/gemini-9-embed", "supportedGenerationMethods": ["embedContent"]},
            {"name": "models/gemini-9-flash-image", "supportedGenerationMethods": ["generateContent"]}]}))
        self.assertEqual(companies.models(three.row("gemini"), KEY), [{"id": "gemini-9-flash", "name": "Nine"}])
        self.assertNotIn(KEY, three.asked[0][0])

    def test_what_goes_wrong_is_said_without_the_key(self):
        for status, words, bad in (
            (401, "isn't valid", True),
            (403, "isn't valid", True),
            (402, "no money", False),
            (429, "too often", False),
            (500, "trouble of its own", False),
        ):
            one = self.company(v1__models=(status, {"error": {"message": f"Incorrect API key provided: {KEY}"}}))
            with self.assertRaises(companies.Trouble) as caught:
                companies.models(one.row("openai"), KEY)
            self.assertIn(words, caught.exception.words)
            self.assertNotIn(KEY[:8], caught.exception.words)
            self.assertEqual(caught.exception.bad_key, bad)
        google = self.company(
            v1beta__models=(400, {"error": {"message": "API key not valid. Please pass a valid API key."}})
        )
        with self.assertRaises(companies.Trouble) as caught:
            companies.models(google.row("gemini"), KEY)
        self.assertTrue(caught.exception.bad_key)

    def test_a_key_never_follows_to_another_address(self):
        other = self.company(v1__models=(200, {"data": []}))
        one = self.company(v1__models=(302, other.row("openai")["address"] + "/v1/models"))
        with self.assertRaises(companies.Trouble):
            companies.models(one.row("openai"), KEY)
        self.assertEqual(other.asked, [])

    def test_nobody_there(self):
        with self.assertRaises(companies.Trouble) as caught:
            companies.models({"name": "Example", "address": "http://127.0.0.1:9", "speaks": "openai"}, KEY)
        self.assertIn("internet", caught.exception.words)

    def test_what_gets_pasted(self):
        self.assertEqual(companies.tidy(f'  "{KEY}"\n'), KEY)
        for wrong in ("", "short", "two words here", "schlüssel-1234567", "x" * 600, None, KEY + "\n" + KEY):
            with self.assertRaises(companies.Trouble):
                companies.tidy(wrong)


if __name__ == "__main__":
    unittest.main()
