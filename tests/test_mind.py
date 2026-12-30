"""The whole way of a thought: the queue, the limits, OpenClaw, the meter and an AI. OpenClaw and AI are stand-ins."""

import json
from pathlib import Path
import tempfile
import threading
import time
import unittest

from worlds import speak
from worlds.brain import NOBODY
from worlds.mind import Mind, Trouble
from worlds.settings import Settings

from ai_help import SHAPE, OpenClaw, Server, events, ollama_says, until

ANSWER = '{"feeling": "calm", "thought": "Chai", "do": []}'


class Thinking(unittest.TestCase):
    kind = {"kind": "ollama", "provider": None, "model": "m-1"}

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.reply = lambda body, send: send(200, ollama_says(ANSWER))
        others = ("/api/generate", "/api/ps")  # what isn't a question
        self.ai = Server(lambda path, body, headers, send: send(200, {}) if path in others else self.reply(body, send))
        self.addCleanup(self.ai.close)
        self.settings = Settings(self.folder / "world", self.ai.address)
        self.settings.put(ai=self.kind)
        self.mind = self.make()

    def make(self, **more):
        (self.folder / "claw").mkdir(exist_ok=True)
        companies = [{"id": "openai", "name": "OpenAI", "address": self.ai.address, "speaks": "openai"}]
        self.nudges = []
        mind = Mind(
            self.settings,
            self.folder / "claw",
            self.folder / "world",
            changed=lambda: self.nudges.append(1),
            gateway="127.0.0.1:9",
            meter_port=0,
            companies=companies,
            **{"env": {}} | more,
        )
        mind.meter.address = ("127.0.0.1", 0)
        mind.start()
        self.addCleanup(mind.stop)
        self.claw = OpenClaw(mind.brain, mind.meter.port)
        self.addCleanup(self.claw.server.close)
        mind.gateway = ("127.0.0.1", self.claw.server.port)
        mind.people(["raju", "asha"])
        return mind

    def think(self, who="raju", user="What now?", **more):
        return self.mind.think(who, f"{who}-000001", "You are " + who, user, SHAPE, **more)

    def trouble(self, *args, **more):
        with self.assertRaises(Trouble) as caught:
            self.think(*args, **more)
        return caught.exception

    def side_by_side(self, *thoughts):
        """Starts them one after the other and gives back the threads."""
        threads = []
        for thought in thoughts:
            threads.append(threading.Thread(target=thought, daemon=True))
            threads[-1].start()
            time.sleep(0.05)
        return threads


class TheWay(Thinking):
    def test_a_thought(self):
        thought = self.think()
        self.assertEqual(
            (thought.text, thought.tokens_in, thought.tokens_out, thought.model, thought.cost),
            (ANSWER, 100, 20, "m-1", None),
        )
        self.assertLess(thought.seconds, 5)
        self.assertEqual(
            self.mind.ai(),
            {
                "words": "m-1 on this computer",
                "state": "fine",
                "seconds": thought.seconds and self.mind.seconds,
                "today": {"thoughts": 1, "tokens": 120, "cost": None},
            },
        )
        self.assertTrue(self.nudges)

    def test_somebody_new_is_introduced_by_itself(self):
        self.assertEqual(self.think("meera").text, ANSWER)
        self.assertIn("meera", self.claw.people())

    def test_the_trial_needs_no_world_and_no_name(self):
        self.mind.people([])
        self.assertEqual(self.mind.try_out("You are kind.", "Say hello", SHAPE, wait=1).text, ANSWER)
        self.assertEqual(self.claw.people(), [NOBODY[False]])

    def test_a_thought_nobody_waits_for_any_more(self):
        """The one on its way is broken off and the one in line leaves it, and nobody else thinks that the AI is gone."""
        slow, wanted, ended = threading.Event(), [True], []
        self.addCleanup(slow.set)
        self.reply = lambda body, send: (slow.wait(20), send(200, ollama_says(ANSWER)))

        def ask():
            try:
                self.mind.try_out("a", "b", SHAPE, wait=1, wanted=lambda: wanted[0])
            except Trouble as trouble:
                ended.append((trouble.kind, trouble.words))
        threads = self.side_by_side(ask, ask)
        until(lambda: self.ai.asked)
        wanted[0] = False
        for thread in threads:
            thread.join(5)
        self.assertEqual(ended, [("slow", "Nobody waits for this thought any more.")] * 2)
        slow.set()
        self.assertEqual(self.think().text, ANSWER)

    def test_openclaw_is_not_there_yet(self):
        there, self.mind.gateway = self.mind.gateway, ("127.0.0.1", 9)
        self.assertEqual((self.trouble().kind, self.mind.ai()["state"]), ("gone", "gone"))
        self.assertIn("OpenClaw", self.mind.ai()["trouble"])
        with self.assertRaises(Trouble):
            self.mind.try_out("a", "b", SHAPE, wait=0)
        threading.Timer(0.5, lambda: setattr(self.mind, "gateway", there)).start()
        self.assertEqual(self.mind.try_out("a", "b", SHAPE, wait=10).text, ANSWER)
        self.assertEqual(self.mind.ai()["state"], "fine")

    def test_openclaw_without_our_plugin_is_not_there_yet(self):
        """On a very slow Mac it came up like that. It starts over by itself, and nobody asks it anything before."""
        self.claw.plugin = False
        self.assertEqual(self.trouble().kind, "gone")
        with self.assertRaises(Trouble) as caught:
            self.mind.try_out("a", "b", SHAPE, wait=0)
        self.assertIn("OpenClaw", caught.exception.words)
        self.assertEqual(self.ai.asked, [])
        self.claw.plugin = True
        self.assertEqual(self.mind.try_out("a", "b", SHAPE, wait=0).text, ANSWER)

    def test_openclaw_comes_back_without_our_plugin(self):
        """It knew everybody before, so nobody would look again."""
        self.think()
        self.claw.plugin, self.claw.extra = False, {"tools": [{"type": "function"}]}
        self.assertEqual(self.trouble().kind, "fault")
        with self.assertRaises(Trouble) as caught:
            self.mind.try_out("a", "b", SHAPE, wait=0)
        self.assertIn("OpenClaw", caught.exception.words)

    def test_words_that_openclaw_adds_are_noticed(self):
        self.claw.extra = {"tools": [{"type": "function", "function": {"name": "exec"}}]}
        self.assertEqual(self.trouble().kind, "fault")
        self.assertEqual(self.ai.asked, [])

    def test_an_answer_that_is_there_counts_even_if_the_way_back_breaks(self):
        self.claw.broken = True
        self.assertEqual(self.think().text, ANSWER)

    def test_an_answer_that_takes_too_long(self):
        from worlds import mind

        gate = threading.Event()
        self.addCleanup(gate.set)
        self.reply = lambda body, send: gate.wait(20)
        old, mind.PATIENCE["ollama"] = mind.PATIENCE["ollama"], 1
        self.addCleanup(mind.PATIENCE.update, ollama=old)
        began = time.monotonic()
        self.assertEqual(self.trouble().kind, "slow")
        self.assertLess(time.monotonic() - began, 5)
        self.assertEqual(self.mind.ai()["state"], "fine")  # one slow thought says nothing about the AI

    def test_openclaw_takes_the_question_and_never_asks_the_ai(self):
        """Then the AI isn't slow, and a smaller one wouldn't help."""
        from worlds import mind

        self.claw.stuck = threading.Event()
        self.addCleanup(self.claw.stuck.set)
        old, mind.PATIENCE["ollama"] = mind.PATIENCE["ollama"], 1
        self.addCleanup(mind.PATIENCE.update, ollama=old)
        trouble = self.trouble()
        self.assertEqual(trouble.kind, "gone")
        self.assertIn("OpenClaw", trouble.words)
        self.assertEqual(self.ai.asked, [])

    def test_closing_ends_everything_at_once(self):
        gate = threading.Event()
        self.addCleanup(gate.set)
        self.reply = lambda body, send: gate.wait(20)
        kinds = []
        threads = self.side_by_side(
            *[lambda who=who: kinds.append(self.trouble(who).kind) for who in ("raju", "asha", "meera")]
        )
        until(lambda: self.ai.asked)
        self.mind.stop()
        for thread in threads:
            thread.join(5)
        self.assertEqual(kinds, ["gone"] * 3)


class TheLine(Thinking):
    def test_one_lane_on_this_computer_urgent_ones_first(self):
        gate, order, most, lock = threading.Event(), [], [0, 0], threading.Lock()

        def reply(body, send):
            if not body:
                return send(404, {})
            with lock:
                most[0] += 1
                most[1] = max(most)
            order.append(body["messages"][1]["content"])
            gate.wait(10)
            with lock:
                most[0] -= 1
            send(200, ollama_says(ANSWER))

        self.reply = reply
        ask = lambda who, **more: lambda: self.think(who, who, **more)
        threads = self.side_by_side(ask("raju"), ask("asha"), ask("meera"), ask("vikram", urgent=True))
        gate.set()
        for thread in threads:
            thread.join(10)
        self.assertEqual(order, ["raju", "vikram", "asha", "meera"])
        self.assertEqual(most[1], 1)

    def test_nobody_thinks_two_things_at_once(self):
        self.settings.keep_key("openai", "sk-very-secret")
        self.settings.put(ai={"kind": "key", "provider": "openai", "model": "m-1"})
        gate, now = threading.Event(), []

        def reply(body, send):
            now.append(body["messages"][1]["content"])
            gate.wait(10)
            send(200, events({"choices": [{"delta": {"content": ANSWER}, "finish_reason": "stop"}]}))

        self.reply = reply
        ask = lambda who, words: lambda: self.think(who, words)
        threads = self.side_by_side(ask("raju", "raju 1"), ask("raju", "raju 2"), ask("asha", "asha 1"))
        until(lambda: len(now) == 2)
        time.sleep(0.3)
        self.assertEqual(sorted(now), ["asha 1", "raju 1"])
        gate.set()
        for thread in threads:
            thread.join(10)
        self.assertEqual(len(now), 3)


class Gone(Thinking):
    def test_one_tries_for_all(self):
        from worlds import mind

        old, mind.FIRST_WAIT = mind.FIRST_WAIT, 1
        self.addCleanup(setattr, mind, "FIRST_WAIT", old)
        self.reply = lambda body, send: send(404, {"error": "model 'm-1' not found"})
        first = self.trouble()
        self.assertEqual(first.kind, "sign_in")
        self.assertLess(first.again_at - time.time() * 1000, 1100)
        for who in ("asha", "raju", "meera"):  # nobody else goes the whole way for the same answer
            self.assertEqual(self.trouble(who).words, first.words)
        self.assertEqual(len(self.ai.asked), 1)
        time.sleep(1.1)
        self.trouble("asha")
        self.trouble("raju")
        self.assertEqual(len(self.ai.asked), 2)
        self.reply = lambda body, send: send(200, ollama_says(ANSWER))
        self.assertGreater(self.mind.held.again_at, time.time() * 1000 + 1000)  # the waits grow
        self.assertEqual(self.mind.try_out("a", "b", SHAPE, wait=1).text, ANSWER)  # a trial doesn't wait
        self.assertEqual(self.think("asha").text, ANSWER)
        self.assertEqual(self.mind.ai()["state"], "fine")

    def test_another_ai_is_a_new_beginning(self):
        self.reply = lambda body, send: send(404, {"error": "model 'm-1' not found"})
        self.trouble()
        self.settings.put(trial={"state": "failed"})  # something else in the settings is none
        self.assertIsNotNone(self.mind.held)
        self.reply = lambda body, send: send(200, ollama_says(ANSWER))
        self.settings.put(ai={"kind": "ollama", "provider": None, "model": "m-2"})
        self.assertEqual(self.think().model, "m-2")

    def test_another_ai_in_the_middle_of_a_thought(self):
        """Nobody waits for the slow one after choosing a quick one."""
        gate, kinds = threading.Event(), []
        self.addCleanup(gate.set)
        self.reply = lambda body, send: gate.wait(20)
        thread = self.side_by_side(lambda: kinds.append(self.trouble().kind))[0]
        until(lambda: self.ai.asked)
        self.reply = lambda body, send: send(200, ollama_says(ANSWER))
        self.settings.put(ai={"kind": "ollama", "provider": None, "model": "m-2"})
        thread.join(3)
        self.assertEqual(kinds, ["busy"])
        self.assertEqual(self.think().model, "m-2")

    def test_a_world_that_rests_gives_the_memory_back(self):
        def last():
            path, body, *_ = self.ai.asked[-1]
            return path, body.get("keep_alive")

        self.think()
        self.mind.rest()
        until(lambda: last() == ("/api/generate", 0))
        self.think()  # the answer to a question from before
        until(lambda: last() == ("/api/generate", 0) and len(self.ai.asked) > 3)
        self.mind.rest(False)
        self.think()
        time.sleep(0.2)
        self.assertEqual(last()[0], "/api/chat")

    def test_an_ollama_doesnt_pile_up_old_pages(self):
        """It keeps everybody's last one in the memory until the model goes."""
        loaded, story = [], []

        def answer(path, body, headers, send):
            if path == "/api/tags":
                send(200, {"models": [{"name": "m-1", "size": 5e9}]})  # 0.75 GB for each old page
            elif path == "/api/ps":
                send(200, {"models": [{"name": name} for name in loaded]})
            elif path == "/api/generate":
                story.append("let go")
                threading.Timer(0.4, loaded.clear).start()  # it needs a moment
                send(200, {"done": True})
            else:
                story.append("asked too early" if loaded and story[-1] == "let go" else "asked")
                loaded[:] = ["m-1"]
                send(200, ollama_says(ANSWER))

        self.ai.answer = answer
        for _ in range(7):
            self.assertEqual(self.think().text, ANSWER)
        self.assertEqual(story, ["asked"] * 3 + ["let go"] + ["asked"] * 3 + ["let go"] + ["asked"])
        self.assertLess(self.mind.seconds, 0.4)  # and it isn't called slow because of that

    def test_the_next_one_waits_until_the_model_is_gone(self):
        gone, asked = threading.Event(), []
        self.addCleanup(gone.set)

        def answer(path, body, headers, send):
            if path == "/api/tags":
                send(200, {"models": [{"name": "m-1", "size": 20e9}]})  # so large that it goes after every second question
            elif path == "/api/ps":
                send(200, {"models": [] if gone.is_set() else [{"name": "m-1"}]})
            elif path == "/api/generate":
                send(200, {"done": True})
            else:
                asked.append(1)
                send(200, ollama_says(ANSWER))

        self.ai.answer = answer
        self.think()
        self.side_by_side(self.think, lambda: self.think("asha"))
        until(lambda: any(path == "/api/ps" for path, *_ in self.ai.asked))
        time.sleep(0.3)
        self.assertEqual(len(asked), 2)
        gone.set()
        until(lambda: len(asked) == 3)

    def test_what_was_measured_counts_more_than_a_guess(self):
        ai = speak.Ollama(self.ai.address, {"m-1": 0.24})
        ai.sizes["m-1"], ai.sizes["m-2"] = 8.0, 8.0
        ai.asked = {"m-1": 8, "m-2": 1}
        self.assertEqual((ai.is_full("m-1", 9), ai.is_full("m-2", 9)), (False, False))
        ai.asked = {"m-1": 9, "m-2": 2}
        self.assertEqual((ai.is_full("m-1", 9), ai.is_full("m-2", 9)), (True, True))

    def test_a_small_model_never_has_to_go(self):
        """The next page of somebody takes the place of their last one, so it can't be more pages than people."""
        ai = speak.Ollama(self.ai.address, {"m-1": 0.24, "m-2": 1.2})
        ai.asked = {"m-1": 500, "m-2": 500}
        self.assertEqual((ai.is_full("m-1", 6), ai.is_full("m-2", 6)), (False, True))

    def test_the_model_from_before_makes_room_for_the_next(self):
        self.think()
        self.settings.put(ai={"kind": "ollama", "provider": None, "model": "m-2"})
        until(lambda: any(path == "/api/generate" and body["model"] == "m-1" for path, body, *_ in self.ai.asked))

    def test_no_ai_and_no_key(self):
        self.settings.put(ai=None)
        self.assertEqual((self.trouble().kind, self.mind.ai()["state"]), ("gone", "gone"))
        self.settings.put(ai={"kind": "key", "provider": "openai", "model": "m-1"})
        self.assertEqual(self.trouble().kind, "sign_in")
        self.settings.keep_key("openai", "sk-very-secret")
        self.reply = lambda body, send: send(
            200, events({"choices": [{"delta": {"content": ANSWER}, "finish_reason": "stop"}]})
        )
        self.assertEqual(self.think().text, ANSWER)
        self.assertEqual(self.mind.ai()["words"], "m-1 from OpenAI")


class TheLimit(Thinking):
    def test_the_day_is_full(self):
        self.settings.put(limits={"thoughts_a_day": 2, "tokens_a_day": None, "pace": "calm"})
        self.think()
        self.think()
        trouble = self.trouble()
        self.assertEqual(trouble.kind, "limit")
        self.assertGreater(trouble.again_at, time.time() * 1000)
        chats = [path for path, *_ in self.ai.asked if path == "/api/chat"]
        self.assertEqual((len(chats), self.mind.ai()["state"]), (2, "gone"))
        self.settings.put(limits={"thoughts_a_day": 3, "tokens_a_day": None, "pace": "calm"})
        self.think()

    def test_many_at_once_do_not_slip_past_it(self):
        self.settings.keep_key("openai", "sk-very-secret")
        self.settings.put(
            ai={"kind": "key", "provider": "openai", "model": "m-1"},
            limits={"thoughts_a_day": 3, "tokens_a_day": None, "pace": "calm"},
        )

        def reply(body, send):
            time.sleep(0.2)
            send(
                200,
                events(
                    {"choices": [{"delta": {"content": ANSWER}, "finish_reason": "stop"}]},
                    {"choices": [], "usage": {"prompt_tokens": 9, "completion_tokens": 1}},
                ),
            )

        self.reply = reply
        ends = []

        def ask(who):
            try:
                self.think(who)
                ends.append("fine")
            except Trouble as trouble:
                ends.append(trouble.kind)

        for thread in self.side_by_side(*[lambda who=f"p{n}": ask(who) for n in range(8)]):
            thread.join(10)
        self.assertEqual((ends.count("fine"), ends.count("limit")), (3, 5))


class HowMuchToAsk(Thinking):
    def test_a_small_local_model_gets_a_narrow_page(self):
        models = [{"name": "m-1:latest", "size": 2 << 30}, {"name": "m-2:latest", "size": 8 << 30}]
        self.reply = lambda body, send: send(200, {"models": models})
        self.assertTrue(self.mind.narrow)
        self.settings.put(ai={**self.kind, "model": "m-2"})
        self.assertFalse(self.mind.narrow)
        self.settings.put(ai={**self.kind, "model": "nobody-knows"})
        self.assertTrue(self.mind.narrow)
        self.settings.keep_key("openai", "sk-1")
        self.settings.put(ai={"kind": "key", "provider": "openai", "model": "m-3"})
        self.assertFalse(self.mind.narrow)

    def test_ollama_is_asked_only_once(self):
        self.reply = lambda body, send: send(200, {"models": [{"name": "m-1", "size": 2 << 30}]})
        self.assertEqual([self.mind.narrow for _ in range(3)], [True] * 3)
        self.assertEqual([path for path, *_ in self.ai.asked], ["/api/tags"])


class OwnClaudeCode(Thinking):
    kind = {"kind": "claude", "provider": None, "model": "claude"}

    def make(self, **more):
        (self.folder / "claw").mkdir(exist_ok=True)
        self.signed("signed_in")
        return super().make(**{"env": {"AW_CLAUDE": "on"}} | more)

    def signed(self, state):
        (self.folder / "claw" / "claude.json").write_text(json.dumps({"state": state}))

    def says(self, status, text, usage=None):
        self.claw.said = (
            status,
            {"choices": [{"message": {"content": text}, "finish_reason": "stop"}], "usage": usage}
            if status == 200
            else {"error": {"message": text}},
        )

    def test_its_answer_is_counted_too(self):
        self.says(200, ANSWER, {"prompt_tokens": 500, "completion_tokens": 50})
        self.assertEqual((self.think().text, self.think().model), (ANSWER, "claude"))
        self.assertEqual(self.mind.ai()["today"], {"thoughts": 2, "tokens": 1100, "cost": None})
        self.assertEqual(self.mind.ai()["words"], "your own Claude Code")
        self.assertEqual(json.loads(self.mind.brain.file.read_text())["models"]["providers"], {})

    def test_what_goes_wrong(self):
        for words, kind in (
            ("Not logged in. Please run /login", "sign_in"),
            ("Claude AI usage limit reached", "busy"),
            ("API Error: 529 Overloaded", "busy"),
            ("Third-party apps now draw from your extra usage, not your plan limits.", "sign_in"),
            ("Host memory is too low", "busy"),
            ("something new", "fault"),
        ):
            self.says(500, words)
            self.settings.put(ai={**self.kind, "model": words})
            self.assertEqual(self.trouble().kind, kind, words)

    def test_nobody_waits_once_the_watcher_has_signed_in(self):
        self.says(200, ANSWER, {"prompt_tokens": 500, "completion_tokens": 50})
        self.signed("signed_out")
        self.assertEqual(self.trouble().kind, "sign_in")
        self.assertIn("nobody is signed in", self.mind.ai()["trouble"])
        self.signed("signed_in")
        self.assertNotIn("trouble", self.mind.ai())
        self.assertEqual(self.think().text, ANSWER)

    def test_it_is_known_before_anybody_tries(self):
        key = {"kind": "key", "provider": "openai", "model": "m-1"}
        for ai, words in ((self.kind, "nobody is signed in"), (None, "No AI"), (key, "no key for OpenAI")):
            self.signed("signed_out")
            self.settings.put(ai=ai)
            self.assertIn(words, self.mind.away().words)
            self.assertEqual(self.mind.ai()["state"], "gone")
            self.assertIn("trouble", self.mind.ai())
        self.signed("signed_in")
        self.settings.put(ai=self.kind)
        self.assertIsNone(self.mind.away())
        self.assertEqual((self.mind.ai()["state"], self.claw.server.asked), ("fine", []))

    def test_a_no_in_spite_of_the_sign_in_is_not_asked_for_again_at_once(self):
        self.says(500, "Third-party apps now draw from your extra usage, not your plan limits.")
        self.assertEqual(self.trouble().kind, "sign_in")
        self.says(200, ANSWER)
        self.assertEqual(self.trouble().kind, "sign_in")

    def test_openclaws_own_no_and_the_one_of_claude_code(self):
        for status, error, kind in (
            (401, {"message": "Unauthorized", "type": "unauthorized"}, "gone"),
            (503, {"message": "wait", "code": "agent_database_starting"}, "gone"),
            (401, {"message": "Invalid API key", "type": "authentication_error"}, "sign_in"),
            (503, {"message": "upstream provider overloaded", "type": "api_error"}, "busy"),
        ):
            self.claw.said = (status, {"error": error})
            self.settings.put(ai={**self.kind, "model": str(error)})
            self.assertEqual(self.trouble().kind, kind)

    def test_nobody_is_asked_while_nobody_is_signed_in(self):
        self.says(200, ANSWER)
        for state in ("missing", "signed_out"):
            self.signed(state)
            self.settings.put(ai={**self.kind, "model": state})
            self.assertEqual(self.trouble().kind, "sign_in")
        self.assertEqual([path for path, _, _ in self.claw.server.asked if "chat" in path], [])

    def test_signed_in_or_not(self):
        self.assertEqual(self.make(env={}).claude()["state"], "off")
        mind = self.make(env={"AW_CLAUDE": "on", "AW_COMMAND": "~/.x/worlds"})
        ask, tell = self.folder / "claw" / "claude.ask", self.folder / "claw" / "claude.json"
        self.assertTrue(ask.exists())
        tell.unlink()
        self.assertEqual((mind.claude()["state"], mind.claude()["command"]), ("starting", "~/.x/worlds claude"))
        for said, state in (("missing", "signed_out"), ("signed_out", "signed_out"), ("signed_in", "signed_in")):
            tell.write_text(json.dumps({"state": said}))
            self.assertEqual(mind.claude()["state"], state)
        tell.write_text("[")
        self.assertEqual(mind.claude()["state"], "starting")


if __name__ == "__main__":
    unittest.main()
