#!/usr/bin/env python3
"""Walks through the first steps of the page as a browser does, in a world that runs already and has no people yet.

    python3 tests/install/walk.py LINK [--pull] [--model NAME] [--patience TIMES]
    python3 tests/install/walk.py LINK --again       only looks whether everybody is still there and goes on

LINK is what the script prints, and the last one counts if there are two. It is good for one visitor, so the walk uses it up.
"""

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from http.cookiejar import CookieJar


class Browser:
    def __init__(self, link: str, patience: float = 1):
        self.patience = patience
        self.page, self.key = link.split("/#")
        self.jar = urllib.request.HTTPCookieProcessor(CookieJar())
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), self.jar)

    def ask(self, path: str, body: dict | None = None, **headers: str) -> tuple[int, str]:
        head = {"content-type": "application/json", "origin": self.page} if body is not None else {}
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(self.page + path, data, head | headers)
        try:
            with self.opener.open(request, timeout=60) as reply:
                return reply.status, reply.read().decode()
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.read().decode()

    def do(self, **what) -> dict:
        status, said = self.ask("/api/do", what)
        answer = json.loads(said)
        check(answer.get("ok"), f"{what['do']}: {status} {said}")
        return answer

    def state(self) -> dict:
        status, said = self.ask("/api/state")
        check(status == 200, f"the state: {status} {said[:300]}")
        return json.loads(said)

    def wait_until(self, what: str, there: Callable[[dict], object], seconds: int) -> dict:
        began, seconds = time.monotonic(), seconds * self.patience
        while not there(state := self.state()):
            passed = time.monotonic() - began
            setup = json.dumps(state["setup"], indent=1)[:3000]
            check(passed < seconds, f"{what}: not after {seconds:.0f} s. The setup says: {setup}")
            time.sleep(1)
        print(f"{what}: after {time.monotonic() - began:.0f} s", flush=True)
        return state


def check(true: object, words: str) -> None:
    if not true:
        sys.exit(f"The walk ended here. {words}")


def come_in(browser: Browser) -> None:
    status, page = browser.ask("/")
    check(status == 200 and "<html" in page and "<script" in page, "there is no page")
    check(browser.ask("/api/state")[0] == 401, "somebody without the key saw the state")
    check(browser.ask("/api/enter", {"key": "wrong"})[0] in (401, 403), "a wrong key was good enough")
    foreign = browser.ask("/api/enter", {"key": browser.key}, origin="http://somewhere.example")
    check(foreign[0] in (400, 401, 403), "a page from somewhere else could enter")
    status, said = browser.ask("/api/enter", {"key": browser.key})
    check(status == 200, f"the key of the link wasn't good enough: {status} {said}")
    print("The link opens the page, and only the link")


def choose_an_ai(browser: Browser, model: str, pull: bool) -> None:
    browser.do(do="look_for_ollama")
    browser.wait_until("Ollama is found", lambda state: state["setup"]["ollama"]["state"] == "found", 60)
    if pull:
        browser.do(do="pull", model=model)
    here = lambda state: model in [one["name"] for one in state["setup"]["ollama"]["models"]]
    browser.wait_until(f"{model} is here", here, 120)
    browser.do(do="use_ollama", model=model)
    browser.do(do="try_ai")
    over = lambda state: (state["setup"]["trial"] or {}).get("state") in ("good", "slow", "bad")
    trial = browser.wait_until("The AI was tried", over, 400)["setup"]["trial"]
    print("  ", trial["words"])
    check(trial["state"] != "bad", "The trial went wrong")


def somebody_thinks(browser: Browser) -> None:
    """The first lines of a story are written in advance, so only what comes after a new thought counts."""
    living = lambda state: state["stage"] == "living" and state["picture"]
    before = browser.wait_until("The world is there", living, 60)["picture"]
    thoughts, last = before["ai"]["today"]["thoughts"], before["feed"][-1]["id"]

    def new(state: dict) -> list[dict]:
        found = [event for event in state["picture"]["feed"] if event["id"] > last]
        return [event for event in found if event["who"] and event["kind"] not in ("you", "world", "wake", "rent")]

    thought = lambda state: state["picture"]["ai"]["today"]["thoughts"] >= thoughts + 2 and new(state)
    state = browser.wait_until("Two thoughts later somebody has done something", thought, 400)
    for event in new(state)[-5:]:
        print("  ", event["clock"], event["words"])


def live(browser: Browser) -> None:
    world = browser.state()["setup"]["worlds"][0]
    check(not world["problems"], str(world["problems"]))
    browser.do(do="start", world=world["id"], clock="story", zone="Europe/Berlin")
    somebody_thinks(browser)
    who = browser.state()["picture"]["people"][0]["id"]
    check(browser.ask(f"/api/person?who={who}")[0] == 200, "nobody can be looked at more closely")
    browser.do(do="pause")
    browser.wait_until("Everybody pauses", lambda state: state["picture"]["paused"] == "you", 30)


def go_on(browser: Browser) -> None:
    picture = browser.state()["picture"]
    check(picture, "the world is gone")
    print(f"Everybody is still there: {', '.join(person['name'] for person in picture['people'])}")
    browser.do(do="go_on")
    somebody_thinks(browser)


def main() -> None:
    read = argparse.ArgumentParser(description=__doc__)
    read.add_argument("link")
    read.add_argument("--model", default="pretend:1b")
    read.add_argument("--pull", action="store_true", help="fetch the model first")
    read.add_argument("--again", action="store_true", help="the second visit, after a stop or an update")
    read.add_argument("--patience", type=float, default=1, help="so many times as long, on a very slow computer")
    chosen = read.parse_args()
    browser = Browser(chosen.link.split()[-1], chosen.patience)
    come_in(browser)
    if chosen.again:
        go_on(browser)
    else:
        choose_an_ai(browser, chosen.model, chosen.pull)
        live(browser)
    print("It lives.")


if __name__ == "__main__":
    main()
