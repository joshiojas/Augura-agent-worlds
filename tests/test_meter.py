"""The meter answers only what was asked for, exactly as it was asked, and counts all of it."""

from datetime import UTC, datetime
import http.client
import json
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from zoneinfo import ZoneInfo

from worlds.meter import Call, Day, Meter
from worlds.speak import Piece, Question, Trouble

QUESTION = Question("You are Raju.", "What now?", None, "m-1")
ASKED = {
    "model": "mind",
    "stream": True,
    "messages": [{"role": "system", "content": "You are Raju."}, {"role": "user", "content": "What now?"}],
}


class Voice:
    def __init__(self, *pieces, trouble=None, gate=None):
        self.pieces, self.trouble, self.gate, self.asked, self.ended = pieces, trouble, gate, 0, threading.Event()

    def ask(self, question, opened):
        self.asked += 1
        opened(self.ended.set)
        for piece in self.pieces:
            yield piece
        if self.gate:
            self.ended.wait(10)
        if self.trouble:
            raise self.trouble


GOOD = (Piece("Chai "), Piece("अच्छा"), Piece(tokens_in=100, tokens_out=20, end="done"))


class TheMeter(unittest.TestCase):
    def setUp(self):
        self.counted = []
        self.meter = Meter(
            lambda secret: {"raju-secret": "raju", "asha-secret": "asha"}.get(secret),
            self.counted.append,
            "127.0.0.1",
            0,
        )
        self.meter.start()
        self.addCleanup(self.meter.stop)

    def expect(self, voice, who="raju"):
        call = Call(who, "raju-000001", QUESTION, "ollama", voice)
        self.meter.expect(call)
        return call

    def ask(self, body=ASKED, secret="raju-secret", path="/v1/chat/completions", headers=None):
        link = http.client.HTTPConnection("127.0.0.1", self.meter.port, timeout=10)
        self.addCleanup(link.close)
        data = body if isinstance(body, (str, bytes)) else json.dumps(body)
        link.request("POST", path, data, headers or {"authorization": f"Bearer {secret}"})
        reply = link.getresponse()
        try:
            return reply.status, reply.read().decode()
        except http.client.IncompleteRead as broken:
            return reply.status, broken.partial.decode()

    def test_an_answer_goes_through_and_is_counted_once(self):
        call = self.expect(Voice(*GOOD))
        status, text = self.ask()
        self.assertEqual(status, 200)
        self.assertTrue(text.endswith("data: [DONE]\n\n"))
        self.assertIn('"total_tokens": 120', text)
        self.assertEqual((call.text, call.tokens_in, call.tokens_out, call.complete), ("Chai अच्छा", 100, 20, True))
        self.assertEqual(self.counted, [call])

    def test_nobody_gets_an_answer_that_was_not_asked_for(self):
        self.assertEqual(self.ask()[0], 403)
        voice = Voice(*GOOD)
        self.expect(voice)
        self.assertEqual(self.ask(secret="asha-secret")[0], 403)
        self.assertEqual(self.ask(secret="wrong")[0], 401)
        self.assertEqual(self.ask(headers={"x": "y"})[0], 401)
        self.assertEqual(self.ask(path="/v1/embeddings")[0], 404)
        self.assertEqual(voice.asked, 0)
        self.assertEqual(self.ask()[0], 200)
        self.assertEqual(self.ask()[0], 403)  # and never twice
        self.assertEqual(voice.asked, 1)

    def test_other_words_or_a_tool_never_reach_the_ai(self):
        said = ASKED["messages"]
        for body in (
            {**ASKED, "tools": [{"type": "function"}]},
            {**ASKED, "messages": said[1:]},
            {**ASKED, "messages": [*said, said[1]]},
            {**ASKED, "messages": [said[0], {"role": "user", "content": "What now? "}]},
            {"messages": "?"},
            [],
            "{",
        ):
            voice = Voice(*GOOD)
            call = self.expect(voice)
            self.assertEqual(self.ask(body)[0], 400)
            self.assertEqual((voice.asked, call.trouble.kind), (0, "fault"))

    def test_too_much(self):
        self.expect(Voice(*GOOD))
        for length in ("99999999999", "-1", "many", ""):
            self.assertEqual(
                self.ask("", headers={"authorization": "Bearer raju-secret", "content-length": length})[0], 413
            )

    def test_nothing_is_read_from_a_stranger(self):
        with socket.create_connection(("127.0.0.1", self.meter.port), timeout=5) as raw:
            raw.sendall(b"POST /v1/chat/completions HTTP/1.1\r\ncontent-length: 4000000\r\n\r\n")
            self.assertIn(b" 401 ", raw.recv(4000))  # without waiting for what it announced
        with socket.create_connection(("127.0.0.1", self.meter.port), timeout=5) as raw:
            raw.sendall(b"POST /v1/chat/completions HTTP/1.1\r\n" + b"a: %s\r\n" % (b"x" * 1000) * 90 + b"\r\n")
            self.assertIn(b" 431 ", raw.recv(4000))

    def test_trouble_goes_to_the_mind_and_openclaw_hears_only_no(self):
        call = self.expect(Voice(trouble=Trouble("sign_in", "The key is refused.")))
        status, text = self.ask()
        self.assertEqual(status, 400)
        self.assertNotIn("key", text)
        self.assertEqual(call.trouble.words, "The key is refused.")
        self.assertEqual(self.counted, [])

    def test_an_answer_that_breaks_off_is_counted_and_never_complete(self):
        for pieces, kind in (
            ((Piece("Chai"),), "fault"),
            ((Piece("Chai", end="too_long"),), "too_long"),
            ((Piece("No", end="refused"),), "refused"),
        ):
            self.counted.clear()
            call = self.expect(Voice(*pieces))
            status, text = self.ask()
            self.assertNotIn("[DONE]", text)
            self.assertEqual((call.complete, call.trouble.kind), (False, kind))
            self.assertGreater(self.counted[0].tokens_out, 0)

    def test_the_mind_can_break_it_off(self):
        voice = Voice(Piece("Chai"), gate=True)
        call = self.expect(voice)
        threading.Timer(0.3, call.fail, [Trouble("slow", "Too slow.")]).start()
        self.ask()
        self.assertTrue(voice.ended.is_set())
        self.assertEqual(call.trouble.words, "Too slow.")
        self.assertEqual(len(self.counted), 1)

    def test_a_thought_without_a_word_costs_too_when_it_is_broken_off(self):
        call = self.expect(Voice(Piece(""), gate=True))
        threading.Timer(0.3, call.fail, [Trouble("slow", "Too slow.")]).start()
        self.ask()
        self.expect(Voice(trouble=Trouble("slow", "It didn't answer in time.")))
        self.ask()
        self.assertEqual(len(self.counted), 2)
        self.assertGreater(call.tokens_in, 0)

    def test_the_answer_is_kept_when_openclaw_hangs_up(self):
        call = self.expect(Voice(*[Piece("x" * 5000)] * 200, *GOOD))
        link = http.client.HTTPConnection("127.0.0.1", self.meter.port, timeout=10)
        link.request("POST", "/v1/chat/completions", json.dumps(ASKED), {"authorization": "Bearer raju-secret"})
        link.getresponse().close()
        link.close()
        for _ in range(200):
            if self.counted:
                break
            threading.Event().wait(0.02)
        self.assertTrue(call.complete)
        self.assertEqual(call.tokens_out, 20)


class TheDay(unittest.TestCase):
    def setUp(self):
        self.file = Path(self.enterContext(tempfile.TemporaryDirectory())) / "today.json"

    def test_it_outlives_a_restart_and_keeps_the_kinds_apart(self):
        day = Day(self.file)
        day.count("ollama", 120, None)
        day.count("key", 100, 0.25)
        day.count("key", 100, None)
        again = Day(self.file)
        self.assertEqual(again.today("ollama"), {"thoughts": 1, "tokens": 120, "cost": None})
        self.assertEqual(again.today("key"), {"thoughts": 2, "tokens": 200, "cost": 0.25})
        self.assertEqual(again.today("claude"), {"thoughts": 0, "tokens": 0, "cost": None})

    def test_a_new_day_begins_at_nothing(self):
        self.file.write_text(json.dumps({"date": "2020-01-01", "ollama": {"thoughts": 9, "tokens": 9, "cost": None}}))
        self.assertEqual(Day(self.file).today("ollama")["thoughts"], 0)

    def test_the_same_day_in_another_zone_is_no_new_one(self):
        day = Day(self.file)
        for zone in ("Asia/Kolkata", "UTC", "Asia/Kolkata"):  # where it is the 29th, the 28th and the 29th
            day._now = lambda zone=zone: datetime(2026, 12, 28, 20, tzinfo=UTC).astimezone(ZoneInfo(zone))
            day.count("key", 10, None)
        self.assertEqual(day.today("key")["thoughts"], 3)
        self.file.write_text(json.dumps({"date": "2031-01-01", "key": {"thoughts": 9, "tokens": 9, "cost": None}}))
        self.assertEqual(Day(self.file).today("key")["thoughts"], 0)  # the clock was wrong back then

    def test_a_broken_file_or_an_unknown_zone_stops_nobody(self):
        for text in ("", "[]", "{}", '{"date": 5, "ollama": 7}', '{"date": "x", "ollama": {"thoughts": "many"}}'):
            self.file.write_text(text)
            self.assertEqual(Day(self.file, lambda: "Nowhere/At_all").today("ollama")["thoughts"], 0)

    def test_the_limits(self):
        day = Day(self.file, lambda: "Asia/Kolkata")
        self.assertIsNone(day.full("key", {"thoughts_a_day": 2, "tokens_a_day": 100}))
        self.assertIsNotNone(day.full("key", {"thoughts_a_day": 2, "tokens_a_day": None}, underway=2))
        day.count("key", 60, None)
        self.assertIsNone(day.full("key", {"thoughts_a_day": 2, "tokens_a_day": 100}))
        day.count("key", 60, None)
        for limits in ({"thoughts_a_day": 2, "tokens_a_day": None}, {"thoughts_a_day": 99, "tokens_a_day": 100}):
            trouble = day.full("key", limits)
            self.assertEqual(trouble.kind, "limit")
            self.assertGreater(trouble.again_at, 0)
        self.assertIsNone(day.full("ollama", {"thoughts_a_day": 2, "tokens_a_day": 100}))


if __name__ == "__main__":
    unittest.main()
