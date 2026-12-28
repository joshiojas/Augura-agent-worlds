"""The setup, with an Ollama of a few lines and a mind that answers from a list."""
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest import mock

from test_ollama import Pretend
from worlds import asks, clean, companies, setup
from worlds.mind import Thought, Trouble
from worlds.settings import Settings

GOOD = json.dumps(
    {
        "feeling": "good",
        "thought": "Two teas. I know.",
        "do": [{"op": "text", "to": "Bela", "say": "tomorrow. promise."}],
    }
)
KEY = "sk-pretend-0123456789abcdef"
CARD = {"id": "harbour", "title": "Harbour", "people": [{"id": name} for name in "abcde"], "problems": []}


class Mind:
    """Answers with what stands in `plan`: seconds, a text, or a Trouble. The last one again and again."""
    def __init__(self, *plan):
        self.plan, self.asked, self.sign = list(plan) or [6], [], "off"

    def try_out(self, system, user, shape, wait=900):
        self.asked.append((system, user))
        does = self.plan.pop(0) if len(self.plan) > 1 else self.plan[0]
        if isinstance(does, Exception):
            raise does
        return (
            Thought(GOOD, 900, 60, does, "m", None)
            if isinstance(does, (int, float))
            else Thought(does, 900, 60, 2.0, "m", None)
        )

    def claude(self):
        return {"state": self.sign, "command": "worlds claude"}


class Case(unittest.TestCase):
    ENV = {"AW_MEMORY_GB": "24"}

    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.there = Pretend(
            models=[{"name": "gemma4:12b", "size": 7_700_000_000}, {"name": "qwen3.5:27b", "size": 17_000_000_000}]
        )
        self.addCleanup(self.there.server_close)
        self.make(Mind())

    def make(self, mind, env=None, address=None):
        self.mind = mind
        self.setup = setup.Setup(
            Settings(self.folder, address or self.there.url),
            mind,
            cards=lambda: [CARD],
            env=self.ENV if env is None else env,
        )
        self.setup.over.wait = lambda seconds=None: time.sleep(0.01)
        self.addCleanup(self.setup.stop)

    def do(self, **body):
        try:
            return True, asks.do(self, body)
        except asks.No as no:
            return False, str(no)

    def tried(self):
        until = time.monotonic() + 5
        while time.monotonic() < until and (self.setup.trial() or {"state": "running"})["state"] == "running":
            time.sleep(0.01)
        return self.setup.trial()


class Choosing(Case):
    def test_before_anything(self):
        state = self.setup.state()
        self.assertEqual((state["ai"], state["trial"], state["ollama"]["state"]), (None, None, "looking"))
        self.assertEqual(state["limits"]["thoughts_a_day"], 3000)
        json.dumps(state)

    def test_ollama_from_the_first_look_to_the_first_thought(self):
        ok, words = self.do(do="look_for_ollama")
        self.assertEqual((ok, words), (True, "Ollama is there, with 2 models."))
        ok, _ = self.do(do="use_ollama", model="gemma4:12b")
        self.assertTrue(ok)
        trial = self.tried()
        self.assertEqual((trial["state"], trial["seconds"], trial["said"]), ("good", 6, "tomorrow. promise."))
        self.assertEqual(
            trial["words"], "A thought takes 6 seconds, so each of the five looks up about every two minutes."
        )
        self.assertEqual(
            self.setup.state()["ai"], {"kind": "ollama", "model": "gemma4:12b", "words": "gemma4:12b on this computer"}
        )
        self.assertIsNone(self.setup.missing())
        self.assertEqual(len(self.mind.asked), 2)               # the second one counts, the first loads the model
        self.assertNotEqual(self.mind.asked[0], self.mind.asked[1])

    def test_a_restart_keeps_it_all(self):
        self.do(do="use_ollama", model="gemma4:12b")
        trial = self.tried()
        self.make(Mind())
        self.assertEqual((self.setup.trial(), self.setup.settings.ai["model"]), (trial, "gemma4:12b"))

    def test_a_restart_in_the_middle_of_a_trial(self):
        self.mind.plan = [Trouble("gone", "OpenClaw is still on its way.")]
        self.do(do="use_ollama", model="gemma4:12b")
        time.sleep(0.05)
        self.setup.stop()
        time.sleep(0.05)
        self.make(Mind())
        self.setup.start()
        self.assertEqual(self.tried()["state"], "good")

    def test_a_model_that_is_not_here(self):
        ok, words = self.do(do="use_ollama", model="llama9:8b")
        self.assertEqual((ok, words), (False, "llama9:8b isn't on this computer yet. Get it first."))
        for name in ("glm-5.4:cloud", "big:120b-cloud"):
            for what in ("use_ollama", "pull"):
                self.assertIn("runs at ollama.com", self.do(do=what, model=name)[1])
        for name in ("", "../../etc", None, 7, "a b"):
            self.assertFalse(self.do(do="use_ollama", model=name)[0])

    def test_no_ollama(self):
        for seen, words in (
            ("", "Get it from ollama.com"),
            ("installed", "isn't running"),
            ("answers", "can't reach it"),
        ):
            self.make(Mind(), env={"AW_OLLAMA_SEEN": seen}, address="http://127.0.0.1:9")
            for body in (
                {"do": "look_for_ollama"},
                {"do": "pull", "model": "gemma4:12b"},
                {"do": "use_ollama", "model": "gemma4:12b"},
            ):
                ok, said = self.do(**body)
                self.assertFalse(ok)
                self.assertIn(words, said)

    def test_ollama_started_while_the_page_is_open(self):
        self.setup.ollama.address, real = "http://127.0.0.1:9", self.setup.ollama.address
        self.setup.settings.put(ai={"kind": "ollama", "provider": None, "model": "gemma4:12b"})
        self.mind.plan = [Trouble("gone", "Ollama is closed."), 6]
        self.assertEqual(self.setup.look()["state"], "missing")
        self.setup.try_ai()
        self.assertEqual(self.tried()["state"], "bad")
        self.setup.ollama.address = real
        self.setup.look()
        self.assertEqual(self.tried()["state"], "good")         # nobody had to press anything

    def test_getting_a_model_and_beginning_with_it(self):
        self.assertTrue(self.do(do="pull", model="qwen3.5:4b")[0])
        until = time.monotonic() + 5
        while time.monotonic() < until and not self.setup.settings.ai:
            time.sleep(0.02)
        self.assertEqual(self.setup.settings.ai["model"], "qwen3.5:4b")
        self.assertEqual(self.tried()["state"], "good")
        self.assertEqual(self.setup.state()["ollama"]["pull"]["percent"], 100)
        self.assertTrue(next(row for row in self.setup.advice() if row["name"] == "qwen3.5:4b")["here"])

    def test_a_restart_in_the_middle_of_getting_a_model(self):
        self.setup.settings.put(pull="qwen3.5:4b")
        self.make(Mind())
        self.setup.start()
        until = time.monotonic() + 5
        while time.monotonic() < until and self.setup.settings.get("pull"):
            time.sleep(0.02)
        self.assertTrue(self.setup.ollama.has("qwen3.5:4b"))
        self.tried()

    def test_a_model_that_arrives_later_changes_nothing(self):
        self.do(do="use_ollama", model="gemma4:12b")
        self.setup.pulling.done("qwen3.5:27b")                  # still being tried
        self.assertEqual(self.setup.settings.ai["model"], "gemma4:12b")
        self.tried()
        self.setup.pulling.done("qwen3.5:27b")                  # works
        self.assertEqual(self.setup.settings.ai["model"], "gemma4:12b")
        self.mind.plan = [Trouble("fault", "No.")]
        self.setup.try_ai()
        self.tried()
        self.setup.pulling.done("qwen3.5:27b")                  # doesn't
        self.assertEqual(self.setup.settings.ai["model"], "qwen3.5:27b")

    def test_a_model_that_turns_out_to_run_far_away_is_not_used(self):
        self.there.models.append({"name": "quick:latest", "size": 400, "remote_host": "https://ollama.com"})
        self.setup.pulling.done("quick")
        self.assertIsNone(self.setup.settings.ai)
        self.there.models.append({"name": "near:latest", "size": 400})
        self.setup.pulling.done("near")
        self.assertEqual(self.setup.settings.ai["model"], "near:latest")
        self.tried()

    def test_stop_getting(self):
        self.assertEqual(self.do(do="stop_pull"), (True, "Nothing was on its way."))
        self.there.plan = ["slow"]
        self.do(do="pull", model="qwen3.5:4b")
        self.assertIn("already stays", self.do(do="stop_pull")[1])
        self.assertIsNone(self.setup.state()["ollama"]["pull"])


class Advice(Case):
    def names(self, **env):
        self.make(Mind(), env=env)
        return [row["name"] for row in self.setup.advice()], [row["name"] for row in self.setup.advice() if row["best"]]

    def test_for_this_computer(self):
        mac = {"AW_CHIP": "Apple M4"}
        fits, best = self.names(AW_MEMORY_GB="24", **mac)
        self.assertEqual(best, ["gemma4:12b"])                  # the largest one we have lived with
        self.assertEqual(self.names(AW_MEMORY_GB="16", **mac)[1], ["qwen3.5:4b"])
        self.assertEqual(self.names(AW_MEMORY_GB="64", **mac)[1], best)
        self.assertEqual(self.names(AW_MEMORY_GB="14")[1], ["qwen3.5:2b-q4_K_M"])
        self.assertTrue(all(row["needs_gb"] <= 14 for row in self.setup.advice()))
        self.assertGreater(len(fits), 1)
        self.assertGreater(len(self.names(AW_MEMORY_GB="64")[0]), len(fits))

    def test_for_a_small_one_and_for_one_we_know_nothing_of(self):
        fits, best = self.names(AW_MEMORY_GB="8")
        self.assertEqual((len(fits), best), (1, []))
        self.assertIn("little memory", self.setup.advice()[0]["words"])
        for env in ({}, {"AW_MEMORY_GB": ""}, {"AW_MEMORY_GB": "plenty"}):
            fits, best = self.names(**env)
            self.assertIsNone(self.setup.state()["advice"]["memory_gb"])
            self.assertEqual(len(best), 1)
            self.assertLessEqual(next(row["needs_gb"] for row in self.setup.advice() if row["best"]), 5)

    def test_a_large_one_is_only_good_to_begin_with_where_it_is_quick(self):
        for more, best in (
            ({}, "qwen3.5:4b"),
            ({"AW_CHIP": "Intel(R) Core(TM) i9-13900K"}, "qwen3.5:4b"),
            ({"AW_GRAPHICS_GB": "8"}, "qwen3.5:4b"),
            ({"AW_GRAPHICS_GB": "16"}, "gemma4:12b"),
        ):
            fits, said = self.names(AW_MEMORY_GB="32", **more)
            self.assertEqual(said, [best], more)
            self.assertIn("gemma4:12b", fits)

    def test_the_only_one_there_is_does_not_fit(self):
        self.names(AW_MEMORY_GB="8")
        self.assertEqual([row["fits"] for row in self.setup.advice()], [False])
        self.names(AW_MEMORY_GB="24")
        self.assertTrue(all(row["fits"] for row in self.setup.advice()))

    def test_a_graphics_card_counts(self):
        self.assertGreater(
            len(self.names(AW_MEMORY_GB="16", AW_GRAPHICS_GB="24")[0]), len(self.names(AW_MEMORY_GB="16")[0])
        )

    def test_models_that_are_here_but_too_large(self):
        self.setup.look()
        rows = {row["name"]: row for row in self.setup.state()["ollama"]["models"]}
        self.assertTrue(rows["gemma4:12b"]["fits"])
        self.assertFalse(rows["qwen3.5:27b"]["fits"])
        self.assertIn("crawl", rows["qwen3.5:27b"]["words"])


class Trying(Case):
    def test_troubles(self):
        cases = (
            ([Trouble("sign_in", "The key was refused.")], "bad", "refused"),
            ([Trouble("slow", "No answer.")], "bad", "No answer"),
            (["I am a helpful assistant."], "bad", "not in a form"),
            (['{"do": []}'], "bad", "not in a form"),
            (["{" * 50_000], "bad", "not in a form"),
            (["nonsense", 3], "good", "3 seconds"),
            ([Trouble("gone", "OpenClaw is still on its way."), 3], "good", "3 seconds"),
            ([RuntimeError(KEY)], "bad", "Something broke"),
        )
        for plan, state, words in cases:
            self.mind.plan = list(plan)
            self.setup.settings.put(ai={"kind": "ollama", "provider": None, "model": "gemma4:12b"})
            self.setup.try_ai()
            trial = self.tried()
            self.assertEqual(trial["state"], state, plan)
            self.assertIn(words, trial["words"])
            self.assertNotIn(KEY, json.dumps(trial))
            self.assertEqual(self.setup.missing() is None, state == "good")

    def test_the_words_change_while_openclaw_is_on_its_way(self):
        seen = []
        self.setup.changed = lambda: seen.append((self.setup.trial() or {}).get("words"))
        self.mind.plan = [
            Trouble("gone", "OpenClaw is still on its way."),
            Trouble("gone", "OpenClaw is still on its way."),
            3,
        ]
        self.setup.settings.put(ai={"kind": "ollama", "provider": None, "model": "gemma4:12b"})
        self.setup.try_ai()
        self.tried()
        self.assertIn("OpenClaw is still on its way.", seen)

    def test_openclaw_starts_so_slowly_that_ollama_misses_a_question(self):
        """It takes every processor meanwhile. That happened on a very slow Mac, and the trial gave up on both."""
        self.mind.plan = [Trouble("gone", "OpenClaw is still on its way."), 6]
        self.setup.settings.put(ai={"kind": "ollama", "provider": None, "model": "gemma4:12b"})
        self.setup.ollama.address = "http://127.0.0.1:9"
        self.assertEqual(self.setup.look()["state"], "missing")
        self.setup.try_ai()
        self.assertEqual(self.tried()["state"], "good")

    def test_the_time_openclaw_took_is_not_the_ai_s(self):
        """An AI that misses one question gets its own patience, also when OpenClaw had used up as much before."""
        waiting = Trouble("gone", "OpenClaw is still on its way.")
        self.mind.plan = [waiting, waiting, waiting, Trouble("gone", "Ollama doesn't answer."), 6]
        self.setup.settings.put(ai={"kind": "ollama", "provider": None, "model": "gemma4:12b"})
        self.assertEqual(self.setup.look()["state"], "found")
        self.setup.over.wait = lambda seconds: time.sleep(0.5)
        with mock.patch.object(setup, "WAIT_FOR_AI", 1):
            self.setup.try_ai()
            self.assertEqual(self.tried()["state"], "good")

    def test_the_words_change_when_a_thought_takes_long(self):
        answer, real = threading.Event(), self.mind.try_out
        self.mind.try_out = lambda *more, **even: answer.wait(5) and real(*more, **even)
        with mock.patch.object(setup, "STILL", 0.05):
            self.do(do="use_ollama", model="gemma4:12b")
        time.sleep(0.3)
        self.assertIn("Still thinking", self.setup.trial()["words"])
        self.assertIn("qwen3.5:9b would be quicker, and so would a key", self.setup.trial()["words"])
        answer.set()
        self.assertEqual(self.tried()["state"], "good")

    def test_another_ai_in_the_middle_of_a_trial(self):
        answers, real = iter([9.0]), self.mind.try_out

        def slow(*more, **even):
            time.sleep(next(answers, 0) / 30)
            return real(*more, **even)
        self.mind.try_out = slow
        self.do(do="use_ollama", model="gemma4:12b")
        self.do(do="use_ollama", model="qwen3.5:27b")
        self.assertEqual(self.tried()["state"], "good")
        time.sleep(0.5)
        self.assertEqual(self.setup.settings.get("trial")["ai"]["model"], "qwen3.5:27b")
        self.assertEqual(self.setup.trial()["state"], "good")

    def test_how_it_feels(self):
        plenty = {"thoughts_a_day": 100_000, "tokens_a_day": None, "pace": "lively"}
        for seconds, people, state, part in (
            (0.4, 5, "good", "less than a second"),
            (30, 5, "good", "each of the five looks up about every three"),
            (60, 5, "slow", "slow afternoon"),
            (300, 5, "slow", "watching paint"),
            (2, 14, "good", "each of the 14"),
        ):
            got, words = setup.feel(seconds, people, plenty, "small:4b")
            self.assertEqual(got, state, words)
            self.assertIn(part, words)
            self.assertEqual("small:4b would be quicker" in words, seconds > 15)

    def test_the_next_smaller_one(self):
        self.setup.look()
        for model, smaller in (
            ("gemma4:12b", "qwen3.5:9b"),
            ("qwen3.5:27b", "gemma4:12b"),
            ("qwen3.5:4b", "qwen3.5:2b-q4_K_M"),
            ("qwen3.5:2b-q4_K_M", None),
        ):
            self.assertEqual(self.setup._quicker({"kind": "ollama", "model": model}), smaller)
        self.assertIsNone(self.setup._quicker({"kind": "key", "provider": "openai", "model": "x"}))

    def test_the_sample_is_a_real_page(self):
        system, user, shape = setup.sample(1)
        self.assertNotIn("{{", user)
        self.assertIn('{"op": "rest", "minutes": 20}', user)
        self.assertGreater(len(system + user), 1500)
        json.dumps(shape)


class Keys(Case):
    LIST = [{"id": "small-2", "name": "Small 2"}, {"id": "claude-haiku-5-5", "name": "Haiku"}]

    def use(self, found=LIST, **body):
        with mock.patch.object(
            companies, "models", side_effect=found if isinstance(found, Exception) else None, return_value=found
        ):
            return self.do(do="use_key", **body)

    def row(self):
        return next(row for row in self.setup.state()["providers"] if row["id"] == "anthropic")

    def test_a_key_then_a_model(self):
        self.assertFalse(self.row()["has_key"])
        self.assertEqual(
            self.use(provider="anthropic", key=f" {KEY}\n"), (True, "The key for Anthropic works. Now pick a model.")
        )
        self.assertTrue(self.row()["has_key"])
        self.assertEqual([model.get("suggested") for model in self.row()["models"]], [None, True])
        self.assertEqual(self.setup.settings.key("anthropic"), KEY)
        self.assertTrue(self.use(provider="anthropic", model="claude-haiku-5-5")[0])
        self.assertEqual(self.tried()["state"], "good")
        self.assertEqual(self.setup.state()["ai"]["words"], "Haiku from Anthropic")
        self.assertEqual(self.setup.state()["limits"]["thoughts_a_day"], 1000)
        self.assertIn(
            "With your limit for a day each of the five looks up about every seven minutes", self.setup.trial()["words"]
        )
        self.do(do="limits", limits={"thoughts_a_day": 5000, "tokens_a_day": None, "pace": "lively"})
        self.assertNotIn("limit", self.setup.trial()["words"])
        self.assertEqual(len(self.mind.asked), 1)               # every question costs money

    def test_the_key_never_comes_back(self):
        self.use(provider="anthropic", key=KEY, model="small-2")
        self.tried()
        self.assertNotIn(KEY, json.dumps(self.setup.state()))
        self.assertNotIn(KEY, (self.folder / "settings.json").read_text())
        self.assertEqual((self.folder / "keys.json").stat().st_mode & 0o777, 0o600)
        self.assertNotIn(KEY, clean(f"some error with {KEY} in it"))
        self.make(Mind())
        self.assertEqual(self.setup.settings.key("anthropic"), KEY)

    def test_a_wrong_key_is_not_kept(self):
        ok, words = self.use(
            companies.Trouble("Anthropic says that this key isn't valid.", bad_key=True), provider="anthropic", key=KEY
        )
        self.assertEqual((ok, self.setup.settings.key("anthropic")), (False, None))
        self.assertIn("isn't valid", self.row()["words"])
        self.assertFalse(self.do(do="use_key", provider="anthropic", key="two words")[0])
        self.assertFalse(self.do(do="use_key", provider="anthropic")[0])
        self.assertFalse(self.do(do="use_key", provider="nobody", key=KEY)[0])

    def test_a_good_key_stays_when_a_worse_one_comes(self):
        self.use(provider="anthropic", key=KEY)
        self.use(companies.Trouble("no", bad_key=True), provider="anthropic", key="sk-another-0123456789")
        self.assertEqual(self.setup.settings.key("anthropic"), KEY)

    def test_a_company_that_can_not_be_asked(self):
        ok, words = self.use(
            companies.Trouble("Anthropic can't be reached. Is the internet there?"), provider="anthropic", key=KEY
        )
        self.assertTrue(ok)
        self.assertIn("nobody checked it yet", words)
        self.assertEqual(self.setup.settings.key("anthropic"), KEY)

    def test_forgetting(self):
        self.use(provider="anthropic", key=KEY, model="small-2")
        self.tried()
        self.assertTrue(self.do(do="forget_key", provider="anthropic")[0])
        self.assertNotIn(KEY, (self.folder / "keys.json").read_text())
        self.assertIsNone(self.setup.state()["ai"])
        self.assertIn("Choose an AI", self.setup.missing())


class Rest(Case):
    def test_claude(self):
        self.assertIn("worlds claude", self.do(do="use_claude", on=True)[1])
        self.assertIsNone(self.setup.trial())
        self.mind.sign = "signed_in"
        self.do(do="use_claude", on=True)
        self.assertEqual(self.tried()["state"], "good")
        self.assertEqual(self.setup.state()["ai"]["words"], "your own Claude Code")
        self.do(do="use_claude", on=False)
        self.assertIsNone(self.setup.settings.ai)

    def test_signed_in_while_the_page_is_open(self):
        self.setup._look_at_claude()
        self.do(do="use_claude", on=True)
        self.setup._look_at_claude()
        self.assertIsNone(self.setup.trial())
        self.mind.sign = "signed_in"
        self.setup._look_at_claude()
        self.assertEqual(self.tried()["state"], "good")         # nobody had to press anything

    def test_limits(self):
        good = {"thoughts_a_day": 500, "tokens_a_day": None, "pace": "calm"}
        self.assertTrue(self.do(do="limits", limits=good)[0])
        self.assertEqual(self.setup.state()["limits"], good)
        for wrong in (
            None,
            {},
            good | {"pace": "wild"},
            good | {"thoughts_a_day": 0},
            good | {"thoughts_a_day": True},
            good | {"thoughts_a_day": 1.5},
            good | {"tokens_a_day": -1},
            good | {"more": 1},
        ):
            self.assertFalse(self.do(do="limits", limits=wrong)[0], wrong)
        self.assertEqual(self.setup.settings.limits, good)

    def test_a_broken_settings_file(self):
        (self.folder / "settings.json").write_text("{nonsense")
        self.make(Mind())
        self.assertIsNone(self.setup.settings.ai)
        self.assertEqual(len(list(self.folder.glob("settings.json.broken-*"))), 1)


if __name__ == "__main__":
    unittest.main()
