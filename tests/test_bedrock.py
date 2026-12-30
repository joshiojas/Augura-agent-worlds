"""Claude in somebody's own AWS account: two kinds of keys, many regions, and a no that has to be read closely."""

from base64 import b64encode
import calendar
import contextlib
import io
import json
import os
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
from unittest import mock

import yaml

from ai_help import Server, events
from test_setup import Case
import worlds
from worlds import bedrock, clean, companies, setup, speak
from worlds.mind import Mind
from worlds.settings import Settings
from worlds.speak import Question, Trouble

# The pair Amazon uses in its own examples. It opens nothing.
ID, SECRET = "AKIAIOSFODNN7EXAMPLE", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
PAIR, WORD = f"{ID}:{SECRET}", "ABSK" + "Qm90" * 30
AMAZON = next(row for row in yaml.safe_load(setup.ADVICE.read_text(encoding="utf-8"))["companies"]
              if row["id"] == "bedrock")
LIST = "/inference-profiles?maxResults=1000&type=SYSTEM_DEFINED"


def short(region):
    """A short-term key, the way Amazon's own tool makes it: an address with a signature in it."""
    inside = (f"bedrock.amazonaws.com/?Action=CallWithBearerToken&X-Amz-Credential={ID}%2F20261230%2F{region}%2Fbedrock"
              f"%2Faws4_request&X-Amz-Security-Token={'T' * 900}&Version=1")
    return "bedrock-api-key-" + b64encode(inside.encode()).decode().rstrip("=")


class Keys(unittest.TestCase):
    def test_the_same_signature_as_amazons_own_library(self):
        """Made with botocore 1.45.10 for the same pair, minute, address and words."""
        for method, host, path, data, signature in (                # the words are "hello" in Hindi
            ("POST", "bedrock-runtime.ap-south-1.amazonaws.com", "/anthropic/v1/messages", "नमस्ते".encode(),
             "294b96f50ea7bf84eb75692381f7d96969a9996d288aabd2264ed9a7fd2d2688"),
            ("GET", "bedrock.ap-south-1.amazonaws.com", LIST, b"",
             "b6e3c9c56bd61182c07a5d45b3337ee721463ed999d9a77ab7d16e2e505e7ec5"),
        ):
            head = bedrock.headers(PAIR, "ap-south-1", method, host, path, data, now=1798650000)
            self.assertEqual(head["x-amz-date"], "20261230T170000Z")
            self.assertTrue(head["authorization"].endswith(f"Signature={signature}"), method)
            self.assertNotIn(SECRET, json.dumps(head))

    def test_the_minute_of_the_signature_is_now(self):
        """Amazon takes it for five minutes, and it counts in UTC."""
        self.addCleanup(time.tzset)
        with mock.patch.dict(os.environ, TZ="Asia/Kolkata"):
            time.tzset()
            when = bedrock.headers(PAIR, "us-east-1", "GET", "host", "/")["x-amz-date"]
        self.assertAlmostEqual(calendar.timegm(time.strptime(when, "%Y%m%dT%H%M%SZ")), time.time(), delta=60)

    def test_what_every_no_means(self):
        for said, words, bad in (
            ("Signature expired: 20261230T1 is now earlier than 20261230T2", "clock", False),
            ("Signature not yet current: 20261230T2 is still later than 20261230T1", "clock", False),
            ("Bearer Token has expired", "has run out", True),
            ("The security token included in the request is expired", "has run out", True),
            ("The security token included in the request is invalid.", "in this region", True),
            ("Authentication failed: Please make sure your API Key is valid.", "Copy it once more", True),
            ("Invalid API Key format: Must start with pre-defined prefix", "Copy it once more", True),
            ("Missing required parameters in the API Key", "Copy it once more", True),
            ("The request signature we calculated does not match the signature you provided.", "Copy it once", True),
            ("Model use case details have not been submitted for this account.", "short form", False),
            ("Model access is denied due to INVALID_PAYMENT_INSTRUMENT", "paid", False),
            ("Not authorized to perform the required actions (aws-marketplace:Subscribe)", "switch on Claude", False),
        ):
            with self.subTest(said=said):
                found = bedrock.trouble(said) or ("", None)
                self.assertIn(words, found[0])
                self.assertIs(found[1], bad)
        # Amazon repeats the name of the user, and that can be any word.
        self.assertIsNone(bedrock.trouble("User: arn:aws:iam::1:user/payments is not authorized to perform: x"))

    def test_what_gets_pasted(self):
        tidy = lambda key, secret=None: companies.tidy(key, AMAZON, secret)
        self.assertEqual(tidy(f' "{WORD}"\n'), WORD)
        self.assertEqual(tidy(short("us-east-1")), short("us-east-1"))
        self.assertEqual(tidy(f"{ID} ", f" {SECRET}\n"), PAIR)
        self.assertEqual(tidy(ID, f'"{SECRET}"'), PAIR)
        self.assertEqual(tidy(PAIR), PAIR)
        plus = SECRET.replace("I/K", "I+K")                     # half of all secrets have one
        self.assertEqual(tidy(ID, plus), f"{ID}:{plus}")
        for key, secret, words in (
            (ID, None, "two parts"),
            (ID, "  ", "two parts"),
            (ID, "short", "Copy both"),
            (ID, SECRET + "\nx", "Copy both"),
            ("ASIA" + ID[4:], SECRET, "begins with AKIA"),
            ("two words", None, "one long word"),
            (SECRET, None, "begins with AKIA"),                 # alone it would go to Amazon as it is
            (f"AWS_SECRET_ACCESS_KEY={SECRET}", None, "begins with AKIA"),
            ("sk-ant-0123456789", None, "begins with ABSK"),
        ):
            with self.subTest(words=words), self.assertRaises(companies.Trouble) as caught:
                tidy(key, secret)
            self.assertIn(words, caught.exception.words)
            self.assertTrue(caught.exception.bad_key)
        for key in (ID, PAIR, WORD, short("us-east-1"), "ASIA" + ID[4:]):
            with self.assertRaises(companies.Trouble) as caught:
                companies.tidy(key, {"speaks": "openai"})       # and nobody else gets to see one
            self.assertIn("Choose Amazon Bedrock", caught.exception.words)

    def test_the_region_inside_a_short_term_key(self):
        self.assertEqual(bedrock.region_of(short("eu-west-2")), "eu-west-2")
        for key in (WORD, PAIR, "bedrock-api-key-", "bedrock-api-key-%%%", "bedrock-api-key-abcd"):
            self.assertIsNone(bedrock.region_of(key))

    def test_a_key_only_goes_to_a_region_of_the_list(self):
        self.assertEqual(bedrock.at(AMAZON, "eu-west-1")["address"],
                         "https://bedrock-runtime.eu-west-1.amazonaws.com/anthropic")
        for wrong in (None, "", "evil.example.com/", "me-central-1"):
            here = bedrock.at(AMAZON, wrong)
            self.assertEqual((here["region"], here["lists"]), ("us-east-1", "https://bedrock.us-east-1.amazonaws.com"))
        self.assertEqual(bedrock.at({"id": "openai"}, "eu-west-1"), {"id": "openai"})


class Stand(unittest.TestCase):
    """Something that answers like Amazon, at an address of our own."""

    def serve(self, answer):
        server = Server(answer)
        self.addCleanup(server.close)
        here = {"address": f"{server.address}/anthropic", "lists": server.address, "region": "ap-south-1"}
        return AMAZON | here, server

    def signed(self, server, key=PAIR):
        """Is the signature the one for what has really arrived?"""
        path, body, head = server.asked[-1]
        with mock.patch.object(bedrock.time, "strftime", return_value=head["x-amz-date"]):
            again = bedrock.headers(key, "ap-south-1", "GET" if body is None else "POST", head["host"], path,
                                    b"" if body is None else json.dumps(body, ensure_ascii=False).encode())
        self.assertEqual(head["authorization"], again["authorization"])


class Listing(Stand):
    def test_only_claude_is_on_the_list(self):
        row = lambda id, name, when: {"inferenceProfileId": id, "inferenceProfileName": name, "createdAt": when}
        company, server = self.serve(lambda path, body, head, send: send(200, {"inferenceProfileSummaries": [
            row("global.anthropic.claude-haiku-5-5", "Global Anthropic Claude Haiku 5.5", "2026-09-01T00:00:00Z"),
            row("apac.amazon.nova-lite-v1:0", "APAC Nova Lite", "2026-11-01T00:00:00Z"),
            row("apac.anthropic.claude-grand-7", "APAC Anthropic Claude Grand 7", "2026-10-01T00:00:00Z"),
            row("global.anthropic.claude-sonnet-4-6", "Global Anthropic Claude Sonnet 4.6", "2026-02-01T00:00:00Z"),
            {"inferenceProfileId": None}]}))
        for key in (WORD, PAIR):
            self.assertEqual(companies.models(company, key), [
                {"id": "global.anthropic.claude-haiku-5-5", "name": "Global Claude Haiku 5.5"},
                {"id": "apac.anthropic.claude-grand-7", "name": "APAC Claude Grand 7"}])
            self.assertEqual(server.asked[-1][0], LIST)
        self.assertEqual(server.asked[0][2]["authorization"], f"Bearer {WORD}")
        self.signed(server)

    def test_the_ones_that_can_not_be_asked_our_way(self):
        """Amazon's page "models-api-compatibility" says which of them know the Messages API."""
        for name, old in (("3-haiku-20240307-v1:0", True), ("sonnet-4-20250514-v1:0", True), ("sonnet-4-6", True),
                          ("opus-4-1-20250805-v1:0", True), ("opus-4-6-v1", True), ("opus-4-7", False),
                          ("opus-4-8", False), ("haiku-4-5-20251001-v1:0", False), ("haiku-5-5", False),
                          ("sonnet-5", False), ("opus-5-6", False)):
            self.assertEqual(bool(bedrock.OLD.search(f"us.anthropic.claude-{name}")), old, name)

    def test_without_the_suggested_one_it_is_the_newest_small_one(self):
        rows = [{"inferenceProfileId": f"us.anthropic.claude-{name}", "createdAt": f"{year}-01-01T00:00:00Z"}
                for name, year in (("haiku-6", 2027), ("haiku-7", 2028), ("grand-7", 2029))]
        company, _ = self.serve(lambda path, body, head, send: send(200, {"inferenceProfileSummaries": rows}))
        self.assertEqual([row["id"][20:] for row in companies.models(company, WORD)], ["haiku-7", "grand-7", "haiku-6"])

    def test_a_no_that_breaks_off(self):
        """The number has to do then. This goes for every company."""
        with socket.create_server(("127.0.0.1", 0)) as server:
            def answer():
                link, _ = server.accept()
                with link:
                    link.recv(9000)
                    link.sendall(b"HTTP/1.1 403 Forbidden\r\ncontent-length: 500\r\n\r\nx")
                    link.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\1\0\0\0\0\0\0\0")       # a reset
            threading.Thread(target=answer, daemon=True).start()
            company = {"name": "OpenAI", "speaks": "openai", "address": f"http://127.0.0.1:{server.getsockname()[1]}"}
            with self.assertRaises(companies.Trouble) as caught:
                companies.models(company, "sk-0123456789")
        self.assertTrue(caught.exception.bad_key)

    def test_a_no_to_the_key_and_a_no_to_the_list(self):
        """Amazon says 403 to both. Only the first one is a bad key."""
        for said, words, bad in (
            ("Authentication failed: Please make sure your API Key is valid.", "doesn't take this key", True),
            ("The security token included in the request is invalid.", "doesn't take this key", True),
            ("The request signature we calculated does not match the signature you provided.", "take this key", True),
            ("Bearer Token has expired", "has run out", True),
            ("Signature expired: 20261230T1 is now earlier than 20261230T2", "clock", False),
            (f"User: arn:aws:iam::1:user/x is not authorized to perform: bedrock:ListInferenceProfiles {ID}",
             "see the list", False),
            ("Access denied", "that is chosen here", False),
        ):
            company, _ = self.serve(lambda path, body, head, send, said=said: send(403, {"Message": said}))
            with self.subTest(said=said), self.assertRaises(companies.Trouble) as caught:
                companies.models(company, PAIR)
            self.assertIn(words, caught.exception.words)
            self.assertNotIn(ID, caught.exception.words)
            self.assertEqual(caught.exception.bad_key, bad)
            self.assertEqual(caught.exception.no_list, "let this key see" in caught.exception.words)


class Thinking(Stand):
    QUESTION = {"model": "global.anthropic.claude-haiku-5-5", "system": "You are Raju.", "user": "बारिश"}

    def ask(self, company, key):
        question = Question(**self.QUESTION, shape={"type": "object"}, key=key)
        return "".join(piece.text for piece in speak.voice(company).ask(question, lambda end: None))

    def test_a_thought_with_either_key(self):
        company, server = self.serve(lambda path, body, head, send: send(200, events(
            {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": '{"say": "chai"}'}},
            {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 4}},
            done=False)))
        for key in (WORD, PAIR):
            self.assertEqual(self.ask(company, key), '{"say": "chai"}')
            path, body, head = server.asked[-1]
            self.assertEqual((path, head["anthropic-version"]), ("/anthropic/v1/messages", "2023-06-01"))
            self.assertEqual((body["model"], body["stream"]), (self.QUESTION["model"], True))
            self.assertNotIn(SECRET, json.dumps(head))
        self.assertEqual(server.asked[0][2]["authorization"], f"Bearer {WORD}")
        self.signed(server)

    def test_what_goes_wrong(self):
        for status, said, words, *kind in (
            (403, "Authentication failed: Please make sure your API Key is valid.", "doesn't take this key"),
            (403, "Bearer Token has expired", "has run out"),
            (401, "The security token included in the request is invalid.", "doesn't take this key"),
            (403, "User: x is not authorized to perform: bedrock:InvokeModel on resource: y", "may not use"),
            (403, "User: arn:aws:iam::1:user/billing is not authorized to perform: bedrock:InvokeModel", "may not use"),
            (403, "User: x is not authorized to perform: bedrock:InvokeModel on resource: y with an explicit deny in a "
                  "service control policy", "without Global"),
            (403, "Your AWS Marketplace subscription for this model is still being processed.", "15 minutes", "gone"),
            (429, "Too many tokens per day, please wait before trying again.", "Service Quotas", "busy"),
            (429, "Too many requests, please wait before trying again.", "too many questions", "busy"),
            (404, "Model use case details have not been submitted for this account.", "short form"),
            (403, "Model access is denied due to INVALID_PAYMENT_INSTRUMENT", "paid"),
            (400, "The provided model identifier is invalid.", "in this region"),
        ):
            company, _ = self.serve(lambda path, body, head, send, status=status, said=said: send(
                status, {"type": "error", "error": {"type": "permission_error", "message": said}}))
            with self.subTest(said=said), self.assertRaises(Trouble) as caught:
                self.ask(company, WORD)
            self.assertEqual(caught.exception.kind, *kind or ["sign_in"])
            self.assertIn(words, caught.exception.words)


class Choosing(Case):
    FOUND = [{"id": "global.anthropic.claude-haiku-5-5", "name": "Global Claude Haiku 5.5"}]

    def use(self, found=FOUND, **body):
        """What `companies.models` was asked, and the answer for the page."""
        with mock.patch.object(companies, "models", side_effect=[found]) as models:
            answer = self.do(do="use_key", provider="bedrock", **body)
        return models.call_args and models.call_args.args, answer

    def row(self):
        return next(row for row in self.setup.state()["providers"] if row["id"] == "bedrock")

    def test_the_region_belongs_to_the_key(self):
        self.assertEqual((self.row()["region"], len(self.row()["regions"])), ("us-east-1", len(AMAZON["regions"])))
        (company, key), (good, _) = self.use(key=ID, secret=SECRET, region="ap-south-1")
        self.assertTrue(good)
        self.assertEqual((company["lists"], key), ("https://bedrock.ap-south-1.amazonaws.com", PAIR))
        self.use(companies.Trouble("no", bad_key=True), key=WORD, region="eu-west-1")
        self.assertEqual(self.row()["region"], "ap-south-1")    # the old key stays, and so does its region
        self.make(self.mind)
        self.assertEqual((self.row()["region"], self.setup.settings.key("bedrock")), ("ap-south-1", PAIR))

    def test_a_short_term_key_knows_better(self):
        (company, _), _ = self.use(key=short("eu-west-2"), region="us-east-1")
        self.assertEqual((company["region"], self.row()["region"]), ("eu-west-2", "eu-west-2"))
        asked, (good, words) = self.use(key=short("us-gov-west-1"), region="us-east-1")
        self.assertEqual((asked, good), (None, False))
        self.assertIn("us-gov-west-1", words)

    def test_a_region_that_is_not_on_the_list(self):
        for region in ("evil.example.com/", "me-central-1", 7, ["us-east-1"]):
            asked, (good, _) = self.use(key=WORD, region=region)
            self.assertEqual((asked, good), (None, False))
        self.assertFalse(self.do(do="use_key", provider="openai", key="sk-0123456789", region="us-east-1")[0])
        self.assertFalse(self.use(key=ID, secret=7)[1][0])

    def test_a_key_that_may_think_but_not_see_the_list(self):
        no = companies.Trouble("It doesn't let this key see the list.", no_list=True)
        _, (good, words) = self.use(no, key=ID, secret=SECRET, region="ap-south-1")
        self.assertTrue(good)
        self.assertIn("nobody checked it yet", words)
        _, (good, words) = self.use(no, model=AMAZON["suggested"])
        self.assertTrue(good, words)
        self.assertEqual(self.tried()["state"], "good")
        self.assertNotIn("words", self.row())
        self.assertEqual((self.setup.settings.key("bedrock"), self.row()["region"]), (PAIR, "ap-south-1"))
        self.assertFalse(self.use(companies.Trouble("no", bad_key=True), model=AMAZON["suggested"])[1][0])

    def test_nobody_is_moved_to_an_ai_that_is_known_not_to_answer(self):
        self.do(do="use_ollama", model="gemma4:12b")
        self.tried()
        gone = companies.Trouble("It can't be reached. Is the internet there?")
        self.assertTrue(self.use(gone, key=WORD)[1][0])         # kept, and nobody checked it
        self.assertEqual(self.use(gone, model=AMAZON["suggested"])[1], (False, gone.words))
        self.assertEqual(self.setup.settings.ai["kind"], "ollama")

    def test_after_a_restart_both_halves_are_still_covered(self):
        with mock.patch.object(worlds, "_hidden", set()):
            Settings(self.folder).keep_key("bedrock", PAIR)
            worlds._hidden.clear()
            Settings(self.folder)
            for half in (ID, SECRET):
                self.assertNotIn(half, clean(f"some error with {half} in it"))

    def test_neither_half_is_seen_anywhere(self):
        with contextlib.redirect_stdout(io.StringIO()) as said:
            self.use(key=ID, secret=SECRET, model=self.FOUND[0]["id"])
            self.tried()
        seen = said.getvalue() + json.dumps(self.setup.state()) + (self.folder / "settings.json").read_text()
        for half in (ID, SECRET):
            self.assertNotIn(half, seen)
            self.assertNotIn(half, clean(f"some error with {half} in it"))
        self.assertEqual(self.setup.state()["ai"]["words"], "Global Claude Haiku 5.5 from Amazon Bedrock")

    def test_the_people_think_in_that_region(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = Settings(Path(folder) / "kept")
            mind = Mind(settings, Path(folder) / "claw", folder, meter_port=0, env={})
            ai = {"kind": "key", "provider": "bedrock", "model": self.FOUND[0]["id"]}
            for region in ("eu-west-1", "ap-south-1"):
                settings.put(regions={"bedrock": region})
                voice = mind._voice(ai)
                self.assertEqual((voice.region, voice.address),
                                 (region, f"https://bedrock-runtime.{region}.amazonaws.com/anthropic"))
                self.assertIs(mind._voice(ai), voice)


if __name__ == "__main__":
    unittest.main()
