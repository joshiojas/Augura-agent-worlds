"""The setup: which AI, does it work, how fast is it, which local model fits this computer. And what the page asks."""
from collections.abc import Callable
import json
import os
from pathlib import Path
import re
import threading
import time

import yaml

from . import asks, bedrock, companies, log, where
from .life import FAST, LEAST_GAP
from .mind import Trouble
from .ollama import NAME, Gone, Ollama, Pulling, Said, is_far_away, same
from .settings import Settings

ADVICE = Path(__file__).with_name("models.yaml")
WAIT_FOR_OPENCLAW = 15 * 60     # seconds a trial waits for it. At the very first start it is still on its way
LONG = 15                       # seconds of a thought from which on the next smaller model is named
STILL = 25                      # seconds until the page says that it is slow, and what would be quicker
ASKING = "Asking somebody how they are. The first thought takes the longest."
SURE = 5  # GB. What we suggest needs no more than this when nobody can say how large the computer is
SMALL = "Very small. In our tries people with such a model were quick and funny, and often mixed things up."
WAIT_FOR_AI = 45                # and for an AI that is busy or can't be reached
DAY_SECONDS, TOKENS_A_THOUGHT = 16.5 * 3600, 2500  # a day as people are awake, and an ordinary question with its answer
NUMBERS = ("nobody", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")

SHORT = {"type": "string", "maxLength": 160}
SAMPLE_WORLD = """You live in a small world: a tea room at a harbour, a pier, a boat shed, and a few people who all know
each other's business. You are one of them, not an assistant. Nobody here serves you and you serve nobody. Nobody wrote
down how your story goes, and it is fine when a day goes wrong.

How it works here
- Everything costs energy. Food and sleep bring it back. Below 20 you are slow and short with people.
- Tea costs 3 coins and brings 8 energy. Soup costs 7 coins and brings 20. Bela gives no credit, she only says so.
- The room costs 12 coins every morning at six. Whoever can't pay twice has to go.
- Work pays by the hour, and only when you are there. A job from the board pays when it is handed in.
- What you say aloud is heard by everybody in the same place. What you text is read by the one you text, later perhaps.
- You only know what you saw, heard, read or remember. If you don't know something, ask somebody or leave it.
- Money is counted for you. You can't give what you don't have, and saying that you paid doesn't pay.

How people talk here
- Texts are short, one line, like people type on a phone. Say one new thing, or answer what you were asked.
- Nobody repeats what was said. Nobody explains the plan, and nobody thanks three times.
- People tease, forget, change the subject, and are now and then plainly wrong. Small things matter: a cup, a chair,
  who said hello and who didn't.

Who you are
"""
SAMPLE_PAGE = """It is Tuesday, 17:45, dry and windy. You are in the tea room.
You have {purse} coins. The room costs 12 a night, so {nights}. Your energy is 55 of 100.

Here with you: Bela and Tom.
Bela: Runs the tea room. Warm, bossy, forgets nothing. You owe her for two teas, and she has mentioned it.
Tom: From the ferry. Tells the same story every day. Lends books, never money.
Not here:
Anna: Your neighbour. She hears everything first, and some of it is true.
Old Pavel: Mends engines in the boat shed. Speaks little, pays on time.

What you remember
- Bela's birthday is on Friday. Tom said it, and Tom is often wrong with days.
- Pavel looks for somebody to scrape a boat, he pays 14 coins.

What is new
{news}

What you did last
- 16:40 You helped Pavel to carry a rope. He nodded.
- 17:20 You asked Tom about the ferry. He told the story of the storm again.
- 17:31 You counted your coins.

On the board: J3 scrape a small boat, 14 coins. J5 write a sign for the ferry, 6 coins.

What you could do now, one or two of these
- text somebody: {{"op": "text", "to": "Anna", "say": "..."}}
- say something, everybody here hears it: {{"op": "say", "say": "..."}}
- buy something: {{"op": "buy", "item": "tea"}}
- go somewhere: {{"op": "go", "place": "the pier"}}
- take a job from the board: {{"op": "take_job", "job": "J5"}}
- remember something for later: {{"op": "remember", "what": "..."}}
- rest for some minutes: {{"op": "rest", "minutes": 20}}

Answer with one JSON object: feeling, thought (one line only you know), do. Plain English.

{end}"""
JONAS = """You are Jonas, 24. You paint boats and want one of your own. You have picked it already: the green one that
nobody has moved for two years. Cheerful, always late, always out of money. You promise things for tomorrow and mean it.
You type in small letters and never use a full stop twice. You like Anna and hope that nobody has noticed.
Everybody has."""
MARTA = """You are Marta, 51. You mend nets by the window of the tea room. Dry, exact, and softer than you let
anybody see. You type whole sentences and never more than ten words. You lost a good friend over eleven coins
once and have not told anybody. You can't stand it when somebody is late, and you save a chair for them anyway."""
SAMPLES = (                                             # who, coins, what is new, the end
    (JONAS, 19, "one more night is paid and then it gets tight", """- 17:41 Bela said: "Jonas. Two teas. Since Sunday."
- 17:43 Anna texted you: "did you really tell Tom that I snore?\"""",
     """Anna just texted you: "did you really tell Tom that I snore?"
You are Jonas. What do you do now?"""),
    (MARTA, 64, "five more nights are no trouble",
     """- 17:40 Tom said: "Did I ever tell you about the storm of ninety-one?"
- 17:44 Anna texted you: "someone left a blue suitcase at the pier\"""",
     """Anna just texted you: "someone left a blue suitcase at the pier"
You are Marta. What do you do now?"""),
)


class Setup:
    """The AI, the keys and the limits. Everything else about a world is in main.py."""

    def __init__(
        self,
        settings: Settings,
        mind,
        *,
        cards: Callable[[], list[dict]],
        life: Callable[[], object] = lambda: None,
        watched: Callable[[], bool] = lambda: True,
        changed: Callable[[], None] = lambda: None,
        env=os.environ,
    ):
        self.settings, self.mind, self.cards, self.life = settings, mind, cards, life
        self.watched, self.changed, self.env = watched, changed, env
        known = yaml.safe_load(ADVICE.read_text(encoding="utf-8"))
        self.local, self.companies = known["local"], {company["id"]: company for company in known["companies"]}
        self.memory, self.room, self.quick = _memory(env, known["kept"])
        self.ollama = Ollama(settings.ollama)
        self.found, self.claude = {"state": "looking", "models": []}, None
        self.pulling = Pulling(
            self.ollama,
            expected=self._size,
            keep=lambda model: settings.put(pull=model),
            done=self._arrived,
            changed=changed,
        )
        self.said_about: dict[str, str] = {}                    # a sentence about a company, until the next try
        self.running: dict | None = None                        # the trial that is on its way
        self.trials = 0
        self.lock = threading.RLock()
        self.wake, self.over = threading.Event(), threading.Event()

    # == what the page sees ==

    def state(self) -> dict:
        ai = self.settings.ai
        return {
            "ai": ai and {name: value for name, value in ai.items() if value} | {"words": self.words(ai)},
            "trial": self.trial(),
            "ollama": {name: value for name, value in self.found.items() if name != "models"}
            | {"models": [self._local(model) for model in self.found["models"]], "pull": self.pulling.state},
            "advice": {"memory_gb": self.memory, "models": self.advice()},
            "providers": [self._company(company) for company in self.companies.values()],
            "claude": self.mind.claude(),
            "worlds": self.cards(),
            "limits": self.settings.limits,
        }

    def words(self, ai: dict) -> str:
        if ai["kind"] == "ollama":
            return f"{ai['model']} on this computer"
        if ai["kind"] == "claude":
            return "your own Claude Code"
        names = {model["id"]: model["name"] for model in self.settings.get("models").get(ai["provider"], [])}
        return f"{names.get(ai['model'], ai['model'])} from {self.companies[ai['provider']]['name']}"

    def trial(self) -> dict | None:
        """The last trial of the AI that is chosen now."""
        with self.lock:
            if self.running:
                return self.trial_of(self.running)
        kept = self.settings.get("trial")
        if not kept or kept["ai"] != self.settings.ai:
            return None
        trial = kept["trial"]
        if "seconds" in trial:  # the limits or the number of people may have changed since
            trial["state"], trial["words"] = feel(
                trial["seconds"], self._people(), self.settings.limits, self._quicker(kept["ai"]))
        return trial

    def _local(self, model: dict) -> dict:
        needs = next(
            (row["needs"] for row in self.local if same(row["name"], model["name"])), round(model["gb"] * 1.2 + 1.5, 1)
        )
        if self.room is None or needs <= self.room:
            return model | {"fits": True} | ({"words": SMALL} if model["gb"] < 2.5 else {})
        return model | {
            "fits": False,
            "words": f"It needs about {needs:g} GB, and this computer has about {max(self.room, 1):g} to spare. "
            "It would crawl.",
        }

    def advice(self) -> list[dict]:
        """The models that fit, the largest first, and one of them is good to begin with. When nothing fits the smallest
        one, with a warning. A large one is only good to begin with where a graphics chip helps."""
        here = [model["name"] for model in self.found["models"]]
        rows = [row for row in self.local if self.room is None or row["needs"] <= self.room]
        extra = ""
        good = [row["name"] for row in rows if row.get("tried") and row["needs"] <= max(self.quick, SURE)]
        best = next(iter(good or [row["name"] for row in rows]), None)
        fits = bool(rows)
        if not fits:
            rows, extra = self.local[-1:], " And this computer has little memory even for this one."
        return [{"name": row["name"], "gb": row["gb"], "needs_gb": row["needs"], "words": row["words"] + extra,
                 "here": any(same(row["name"], name) for name in here), "fits": fits, "best": row["name"] == best}
                for row in rows]

    def _size(self, model: str) -> float | None:
        return next((row["gb"] for row in self.local if same(row["name"], model)), None)

    def _quicker(self, ai: dict) -> str | None:
        """The next smaller model, for an Ollama that takes long."""
        if ai["kind"] != "ollama":
            return None
        here = (row["gb"] for row in self.found["models"] if same(row["name"], ai["model"]))
        gb = next(here, None) or self._size(ai["model"]) or 0
        return next((row["name"] for row in self.local if row["gb"] < 0.9 * gb), None)

    def _company(self, company: dict) -> dict:
        id, listed = company["id"], self.settings.get("models").get(company["id"])
        models = listed or [{"id": company["suggested"], "name": company["suggested"]}]
        chosen = companies.suggested(company, [model["id"] for model in models])
        row = {
            "id": id,
            "name": company["name"],
            "key_page": company["key_page"],
            "has_key": self.settings.key(id) is not None,
            "models": [
                model | ({"suggested": True} if model["id"] == chosen else {}) for model in models
            ],
        }
        if regions := company.get("regions"):
            here = self._at(company)["region"]
            row |= {"regions": [{"id": region, "name": name} for region, name in regions.items()], "region": here}
        return row | ({"words": self.said_about[id]} if id in self.said_about else {})

    def _at(self, company: dict, region: str | None = None) -> dict:
        return bedrock.at(company, region or self.settings.get("regions").get(company["id"]))

    # == looking for Ollama ==

    def start(self) -> None:
        """Begins to look for Ollama, and goes on with what a restart broke off."""
        threading.Thread(target=self._keep_looking, name="look for Ollama", daemon=True).start()
        if pull := self.settings.get("pull"):
            log(f"Going on with getting {pull}")
            self.pulling.start(pull)
        kept = self.settings.get("trial")
        if kept and kept["trial"]["state"] == "running" and kept["ai"] == self.settings.ai:
            self.try_ai()

    def stop(self) -> None:
        self.over.set()
        self.wake.set()
        self.pulling.close()

    def look(self) -> dict:
        """Looks once, now. The words say what to do."""
        try:
            version = self.ollama.version()
            found = {"state": "found", "version": version, "models": self.ollama.models()}
        except Gone:
            found = {"state": "missing", "models": [], "words": self._missing()}
        except Said as no:
            words = (
                "Ollama is there but refuses to talk to us. Close it, get the newest one from ollama.com/download "
                "and open it again."
                if no.status == 403
                else "Something answers where Ollama should be, but it isn't Ollama."
            )
            found = {"state": "missing", "models": [], "words": words}
        before, self.found = self.found, found
        if found != before:
            if found["state"] != before["state"]:
                log(
                    f"Ollama {found['version']} is there"
                    if found["state"] == "found"
                    else "Ollama isn't there. That's fine if you use another AI"
                )
            self.changed()
            self._try_again(before)
        return found

    def _missing(self) -> str:
        seen = self.env.get("AW_OLLAMA_SEEN", "")
        if seen == "answers":
            return (
                "Ollama runs on this computer, but the world can't reach it. "
                "Stop the world in the terminal and start it again. "
                'If that doesn\'t help, switch on "Expose Ollama to the network" in Ollama\'s settings. '
                "Everybody in your network can use it then."
            )
        if seen == "installed":
            return "Ollama is on this computer but isn't running. Open it, this page notices by itself."
        return "No Ollama found on this computer. Get it from ollama.com/download and open it. This page notices."

    def _try_again(self, before: dict) -> None:
        """Ollama came back: a trial that failed only because it was away is worth another go."""
        trial, ai = self.trial(), self.settings.ai
        if ai and ai["kind"] == "ollama" and before["state"] == "missing" and self.found["state"] == "found" and trial \
                and trial["state"] == "bad" and any(same(model["name"], ai["model"]) for model in self.found["models"]):
            self.try_ai()

    def _look_at_claude(self) -> None:
        """When somebody signed in with Claude Code in the terminal, the page hears of it and the try begins."""
        before, self.claude = self.claude, self.mind.claude()["state"]
        if before == self.claude:
            return
        self.changed()
        ai, trial = self.settings.ai, self.trial()
        if self.claude == "signed_in" and ai and ai["kind"] == "claude" and (not trial or trial["state"] == "bad"):
            self.try_ai()

    def _keep_looking(self) -> None:
        soon = [1, 2, 4, 8]                                     # on Linux the way to Ollama opens a moment after us
        while not self.over.is_set():
            for look in (self.look, self._look_at_claude):
                try:
                    look()
                except Exception as error:
                    log(f"Looking for an AI broke: {where(error)}")
            self.wake.clear()
            waits = (self.settings.ai or {}).get("kind") == "claude" and self.claude != "signed_in"
            missing = self.found["state"] != "found" or waits
            self.wake.wait(soon.pop(0) if missing and soon else 30 if not self.watched() else 3 if missing else 10)

    # == getting a model ==

    def pull(self, model: str) -> str:
        if self.found["state"] != "found" and self.look()["state"] != "found":
            raise asks.No(self.found["words"])
        if is_far_away(model):
            raise asks.No("That one runs at ollama.com, not on this computer. What people say here should stay here.")
        self.pulling.start(model)
        log(f"Getting {model}")
        return f"Getting {model}. You can look around in the meantime."

    def _arrived(self, model: str) -> None:
        """The first one is used at once. Whoever has an AI that works, or is just trying one, chooses alone."""
        have = next((row["name"] for row in self.look()["models"] if same(row["name"], model)), None)
        ai, trial = self.settings.ai, self.trial()                  # not in the list: it runs at ollama.com
        if have and (ai is None or ai["kind"] == "ollama" and (not trial or trial["state"] == "bad")):
            self.use({"kind": "ollama", "provider": None, "model": have})

    # == choosing ==

    def use(self, ai: dict) -> None:
        self.settings.put(ai=ai)
        log(f"The people here think with {self.words(ai)}")
        self.try_ai()

    def use_ollama(self, model: str) -> str:
        found = self.look()
        if found["state"] != "found":
            raise asks.No(found["words"])
        have = next((row["name"] for row in found["models"] if same(row["name"], model)), None)
        if is_far_away(model):
            raise asks.No("That one runs at ollama.com, not on this computer. What people say here should stay here.")
        if not have:
            raise asks.No(f"{model} isn't on this computer yet. Get it first.")
        self.use({"kind": "ollama", "provider": None, "model": have})
        return f"Trying {have}."

    def use_key(
        self, provider: str, key: str | None, model: str | None, secret: str | None = None, region: str | None = None
    ) -> str:
        company = self.companies.get(provider)
        if not company:
            raise asks.No("That company isn't on the list.")
        name = company["name"]
        if region and region not in company.get("regions", ()):
            raise asks.No(f"{name} isn't in that region. Choose one from the list.")
        self.said_about.pop(provider, None)
        try:
            fresh = companies.tidy(key, company, secret) if key else None
            home = bedrock.region_of(fresh) if fresh and "regions" in company else None
            if home and home not in company["regions"]:
                raise companies.Trouble(f"This key was made in the region {home}, and the people can't think there. "
                                        "Make one in a region of the list.", bad_key=True)
            company = self._at(company, home or region if fresh else None)
            if not fresh and not self.settings.key(provider):
                raise asks.No(f"There is no key for {name} yet.")
            listed = self.settings.get("models").get(provider)
            if fresh or not listed:
                try:
                    found = companies.models(company, fresh or self.settings.key(provider))
                except companies.Trouble as trouble:
                    if trouble.bad_key or not (fresh or model and trouble.no_list):
                        raise
                    found = []                                  # the trial will show if it's good
                    if fresh:
                        self.said_about[provider] = trouble.words + " The key is kept, but nobody checked it yet."
                if fresh:
                    self._keep(company, fresh)
                    log(f"There is a key for {name} now")
                if found:
                    self.settings.put(models=self.settings.get("models") | {provider: found})
        except companies.Trouble as trouble:
            self.said_about[provider] = trouble.words
            self.changed()
            raise asks.No(trouble.words) from None
        if not model:
            self.changed()
            return self.said_about.get(provider) or f"The key for {name} works. Now pick a model."
        self.use({"kind": "key", "provider": provider, "model": model})
        return f"Trying {self.words(self.settings.ai)}."

    def _keep(self, company: dict, key: str) -> None:
        if "region" in company:
            self.settings.put(regions=self.settings.get("regions") | {company["id"]: company["region"]})
        self.settings.keep_key(company["id"], key)

    def forget_key(self, provider: str) -> str:
        if provider not in self.companies:
            raise asks.No("That company isn't on the list.")
        self.settings.keep_key(provider, None)
        self.said_about.pop(provider, None)
        self.settings.put(models={name: rows for name, rows in self.settings.get("models").items() if name != provider})
        ai = self.settings.ai
        if ai and ai["provider"] == provider:
            self.settings.put(ai=None)
        log(f"The key for {self.companies[provider]['name']} is deleted")
        name = self.companies[provider]["name"]
        return f"The key for {name} is deleted here. To be sure nobody uses it, delete it on their page as well."

    def use_claude(self, on: bool) -> str:
        ai = self.settings.ai
        if not on:
            if ai and ai["kind"] == "claude":
                self.settings.put(ai=None)
            return "Fine, without it."
        claude = self.mind.claude()
        self.settings.put(ai={"kind": "claude", "provider": None, "model": "claude"})
        if claude["state"] == "signed_in":
            self.try_ai()
            return "Trying your Claude Code."
        self.changed()
        return claude.get("words") or f"One step in the terminal: {claude['command']}"

    # == does it work, and how does it feel ==

    def try_ai(self) -> str:
        ai = self.settings.ai
        if not ai:
            raise asks.No("Choose an AI first.")
        with self.lock:
            if self.running and self.running["ai"] == ai:
                return "It is being tried right now."
            self.trials += 1
            self.running = {"ai": ai, "state": "running", "words": ASKING}
        self.settings.put(trial={"ai": ai, "trial": self.trial_of(self.running)})
        threading.Thread(target=self._run_trial, args=(ai, self.trials), name="trial", daemon=True).start()
        self.changed()
        return f"Trying {self.words(ai)}."

    @staticmethod
    def trial_of(running: dict) -> dict:
        return {name: value for name, value in running.items() if name != "ai"}

    def _run_trial(self, ai: dict, number: int) -> None:
        def show(trial: dict) -> None:
            with self.lock:
                if self.trials != number or self.over.is_set():     # when the program ends, the next one tries again
                    return
                self.running = {"ai": ai} | trial if trial["state"] == "running" else None
            if trial["state"] != "running" and self.settings.ai == ai:
                self.settings.put(trial={"ai": ai, "trial": trial})
                log(f"Trying {self.words(ai)}: {trial['words']}")
            self.changed()
        later = threading.Timer(STILL, self._still_thinking, (ai, show))
        later.daemon = True
        later.start()
        try:
            show(self._ask_somebody(ai, number, show))
        except Exception as error:
            show({"state": "bad", "words": f"Something broke in here while trying it ({where(error)}). Try once more."})
        finally:
            later.cancel()

    def _still_thinking(self, ai: dict, show: Callable[[dict], None]) -> None:
        """Whoever has a slow computer hears early what would be quicker, and doesn't have to wait for the end."""
        words, quicker = "Still thinking. You can choose another one, nobody has to wait for this.", self._quicker(ai)
        if ai["kind"] == "ollama":
            words = (
                "Still thinking, so this model is slow on this computer. "
                f"{f'{quicker} would be quicker, and so would' if quicker else 'Quicker would be'} a key from an AI"
                " company. You can switch now, nobody has to wait for this."
            )
        with self.lock:
            if self.running and self.running["ai"] == ai and self.running["words"] == ASKING:
                show({"state": "running", "words": words})

    def _ask_somebody(self, ai: dict, number: int, show: Callable[[dict], None]) -> dict:
        """One or two real questions. The second one counts, because the first has to load the model."""
        began, thought, said, unreadable = time.monotonic(), None, None, 0
        ready = began                                           # since then OpenClaw isn't the reason any more
        while thought is None:
            if self.trials != number or self.over.is_set():
                return {"state": "bad", "words": "This was broken off."}
            try:
                thought = self.mind.try_out(*sample(1), wait=2)
                said = read_answer(thought.text)
                if said is None:
                    unreadable, thought = unreadable + 1, None
                    if unreadable == 3:
                        return {
                            "state": "bad",
                            "words": "It answers, but not in a form anybody here could use. Choose another model.",
                        }
            except Trouble as trouble:
                now = time.monotonic()
                if "OpenClaw" in trouble.words:
                    ready = now
                if now - (began if ready == now else ready) > self._worth_waiting(ai, trouble):
                    return {"state": "bad", "words": trouble.words}
                show({"state": "running", "words": trouble.words})
                self.over.wait(3)
        if 4 < thought.seconds < 90 and ai["kind"] == "ollama":
            show({"state": "running", "words": "It works. Asking once more, to see how fast it is.", "said": said})
            try:
                again = self.mind.try_out(*sample(2), wait=2)
                thought, said = again, read_answer(again.text) or said
            except Trouble:
                pass
        state, words = feel(thought.seconds, self._people(), self.settings.limits, self._quicker(ai))
        return {"state": state, "seconds": round(thought.seconds, 1), "words": words, "said": said}

    def _worth_waiting(self, ai: dict, trouble: Trouble) -> float:
        """How many seconds. An Ollama that is closed or a key that is refused won't get better by waiting."""
        if trouble.kind not in ("gone", "busy"):
            return 0
        if "OpenClaw" in trouble.words:  # it keeps a slow computer so busy that an Ollama may not answer meanwhile
            return WAIT_FOR_OPENCLAW
        return WAIT_FOR_AI if ai["kind"] != "ollama" or self.look()["state"] == "found" else 0

    def _people(self) -> int:
        """How many share the AI: those who live here, or those of the first world on the list."""
        life = self.life()
        if life:
            return len(life.world.people)
        return next((len(card["people"]) for card in self.cards() if card["people"]), 5)

    def limits(self, limits: object) -> str:
        fits = isinstance(limits, dict) and set(limits) == {"thoughts_a_day", "tokens_a_day", "pace"}
        thoughts, tokens = (limits["thoughts_a_day"], limits["tokens_a_day"]) if fits else (None, None)
        if not fits or limits["pace"] not in ("calm", "lively"):
            raise asks.No("The limits need thoughts_a_day, tokens_a_day and a pace, calm or lively.")
        if type(thoughts) is not int or not 10 <= thoughts <= 1_000_000:
            raise asks.No("Thoughts a day has to be a whole number from 10 to 1,000,000.")
        if tokens is not None and (type(tokens) is not int or not 10_000 <= tokens <= 10**12):
            raise asks.No("Tokens a day has to be a whole number, 10,000 or more. Or leave it empty.")
        self.settings.put(limits={"thoughts_a_day": thoughts, "tokens_a_day": tokens, "pace": limits["pace"]})
        self.changed()
        return "Kept."

    def missing(self) -> str | None:
        """What stands in the way of a start, on the side of the AI."""
        ai, trial = self.settings.ai, self.trial()
        if not ai:
            return "Choose an AI first. Without one nobody here can think."
        if not trial or trial["state"] == "bad":
            why = f" {trial['words']}" if trial else ""
            return f"The people can't think yet with {self.words(ai)}.{why} Try it again, or choose another one."
        if trial["state"] == "running":
            return f"{self.words(ai)} is being tried right now. One moment."
        return None


def _memory(env: dict, kept: dict) -> tuple[float | None, float | None, float]:
    """(what the computer has, what is left for a model, how large a model may be there and still be quick), in GB. The
    first two are None when the script couldn't tell."""
    number = lambda name: float(env[name]) if re.fullmatch(r"\d{1,5}(\.\d+)?", env.get(name, "").strip()) else None
    memory, card = number("AW_MEMORY_GB"), number("AW_GRAPHICS_GB")
    rooms = ([max(memory - kept["docker"] - kept["system"], 0)] if memory else []) + ([card] if card else [])
    memory = int(memory) if memory and memory.is_integer() else memory
    room = max(rooms) if rooms else None
    quick = room if room and env.get("AW_CHIP", "").startswith("Apple") else card   # there all the memory is the card's
    return memory or None, room, quick or 0


def sample(number: int) -> tuple[str, str, dict]:
    """(system, user, shape) as they come in a real world, a little shorter. Two people, so nothing is remembered."""
    who, purse, nights, news, end = SAMPLES[number % 2]
    one_of = lambda *names: {"type": "string", "enum": list(names)}
    thing = lambda **fields: {
        "type": "object", "additionalProperties": False, "required": list(fields), "properties": fields}
    steps = [thing(op=one_of(op), **fields) for op, fields in (
        ("text", {"to": one_of("Anna", "Bela", "Tom", "Pavel"), "say": SHORT}),
        ("say", {"say": SHORT}),
        ("buy", {"item": one_of("tea", "soup")}),
        ("go", {"place": one_of("the pier", "the boat shed", "your room")}),
        ("take_job", {"job": one_of("J3", "J5")}),
        ("remember", {"what": SHORT}),
        ("rest", {"minutes": {"type": "integer", "minimum": 5, "maximum": 120}}),
    )]
    shape = thing(feeling=one_of("good", "tired", "hungry", "worried", "annoyed", "curious"), thought=SHORT,
                  do={"type": "array", "minItems": 1, "maxItems": 2, "items": {"anyOf": steps}})
    return SAMPLE_WORLD + who, SAMPLE_PAGE.format(purse=purse, nights=nights, news=news, end=end), shape


def read_answer(text: str) -> str | None:
    """What somebody said in their answer, or thought when they said nothing. None when nobody could use the answer."""
    begin = text.find("{")
    try:
        answer, _ = json.JSONDecoder().raw_decode(text[begin:]) if begin >= 0 else (None, 0)
    except (ValueError, RecursionError):
        return None
    if not isinstance(answer, dict) or not isinstance(answer.get("do"), list) or not answer["do"]:
        return None
    for step in answer["do"]:
        if isinstance(step, dict) and isinstance(step.get("say"), str) and step["say"].strip():
            return step["say"].strip()[:400]
    thought = answer.get("thought")
    return thought.strip()[:400] if isinstance(thought, str) and thought.strip() else None


def feel(seconds: float, people: int, limits: dict, quicker: str | None = None) -> tuple[str, str]:
    """("good" or "slow", how life will feel), worked out the way life.Pace does it for an ordinary hour of the day."""
    pace = limits["pace"]
    busy = FAST[pace] * (1 if pace == "lively" else 0.6)        # the part of an hour the AI really thinks
    by_ai = max(LEAST_GAP[pace] / 1000, people * seconds / busy)
    most = min(limits["thoughts_a_day"], (limits["tokens_a_day"] or 1 << 60) / TOKENS_A_THOUGHT)
    by_limit = people * DAY_SECONDS / (0.7 * most)
    count = NUMBERS[people] if people < len(NUMBERS) else str(people)
    thought = f"A thought takes {'less than a second' if seconds < 1 else _so_long(seconds)}"
    hint = f" {quicker} would be quicker." if quicker and seconds > LONG else ""
    each = f"each of the {count} looks up about every {_so_long(max(by_ai, by_limit), rough=True)}"
    if by_limit > 1.5 * by_ai:
        return "good", f"{thought}. With your limit for a day {each}, and at once when something happens.{hint}"
    if by_ai > 1200:
        return "slow", f"{thought}, so {each}. That is like watching paint dry.{hint}"
    if by_ai > 300:
        return "slow", f"{thought}, so {each}. It works, but life here will be a slow afternoon.{hint}"
    return "good", f"{thought}, so {each}.{hint}"


def _so_long(seconds: float, rough: bool = False) -> str:
    if seconds < 90 and not rough:
        whole = max(1, round(seconds))
        return "a second" if whole == 1 else f"{whole} seconds"
    minutes = round(seconds / 60)
    if minutes <= 1:
        return "minute" if rough else "a minute"
    count = NUMBERS[minutes] if minutes < len(NUMBERS) else str(minutes)
    return f"{count} minutes"


# == what the page can ask for ==

def _text(body: dict, name: str, most: int = 200) -> str:
    value = body.get(name)
    if not isinstance(value, str) or not value.strip() or len(value) > most:
        raise asks.No(f"This needs {name}.")
    return value.strip()


def _model(body: dict) -> str:
    model = _text(body, "model")
    if not NAME.fullmatch(model):
        raise asks.No("That isn't the name of a model. They look like this: gemma4:12b")
    return model


@asks.ask("use_ollama")
def use_ollama(app, body):
    return app.setup.use_ollama(_model(body))


@asks.ask("pull")
def pull(app, body):
    return app.setup.pull(_model(body))


@asks.ask("stop_pull")
def stop_pull(app, body):
    model = app.setup.pulling.stop()
    return f"Stopped. What is here of {model} already stays." if model else "Nothing was on its way."


@asks.ask("look_for_ollama")
def look_for_ollama(app, body):
    found = app.setup.look()
    if found["state"] != "found":
        raise asks.No(found["words"])
    count = len(found["models"])
    return f"Ollama is there, with {'no model yet' if not count else 'one model' if count == 1 else f'{count} models'}."


@asks.ask("use_key")
def use_key(app, body):
    key, model, secret, region = (body.get(name) for name in ("key", "model", "secret", "region"))
    if (
        any(part is not None and not isinstance(part, str) for part in (key, secret, region))
        or model is not None
        and not (isinstance(model, str) and 0 < len(model) <= 150)
    ):
        raise asks.No("That isn't a key and a model.")
    return app.setup.use_key(_text(body, "provider", 40), key, model, secret, region)


@asks.ask("forget_key")
def forget_key(app, body):
    return app.setup.forget_key(_text(body, "provider", 40))


@asks.ask("use_claude")
def use_claude(app, body):
    return app.setup.use_claude(body.get("on") is True)


@asks.ask("try_ai")
def try_ai(app, body):
    return app.setup.try_ai()


@asks.ask("limits")
def limits(app, body):
    return app.setup.limits(body.get("limits"))


@asks.ask("start")
def start(app, body):
    clock = body.get("clock")
    if clock not in ("now", "story"):
        raise asks.No("The clock is either now or story.")
    return app.begin(_text(body, "world", 80), clock, _text(body, "zone", 80))


@asks.ask("start_over")
def start_over(app, body):
    if body.get("sure") is not True:
        raise asks.No("This deletes everybody and everything they own, so it needs sure: true.")
    return app.start_over()
