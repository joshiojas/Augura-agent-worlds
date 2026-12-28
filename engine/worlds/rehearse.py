"""Plays days of a world in a minute, so that its maker sees whether people can live there.

    python -m worlds.rehearse worlds/chai-stall --days 7                                  with an AI that throws dice
    python -m worlds.rehearse worlds/chai-stall --ollama qwen3.5:2b-q4_K_M --looks 30
                                            with a real one; prints every page and answer

It uses a ledger in a temporary folder and touches nothing else. Living worlds don't notice it.
"""

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import urllib.error
import urllib.request

from . import life as living, picture, pretend, speak, store
from .steps import HOUR
from .world import read


def main(argv=None):
    ask = argparse.ArgumentParser(prog="python -m worlds.rehearse", description="Plays days of a world in a minute.")
    ask.add_argument("world", help="the folder of the world")
    ask.add_argument("--days", type=float, default=3)
    ask.add_argument("--seed", type=int, default=1, help="another number is another story")
    ask.add_argument("--thoughts", type=int, default=300, help="the daily limit")
    ask.add_argument("--pace", choices=("calm", "lively"), default="calm")
    ask.add_argument("--seconds", type=float, default=6, help="how long a thought of the pretend AI takes")
    ask.add_argument("--zone", default="UTC")
    ask.add_argument("--story", action="store_true", help="print everything that happens")
    ask.add_argument("--ollama", metavar="MODEL", help="think with this model of your Ollama")
    ask.add_argument("--looks", type=int, default=20, help="with --ollama: stop after so many")
    ask.add_argument(
        "--page", choices=("small", "full"), help="small AIs get a short page with few choices. As in a real world"
    )
    ask.add_argument("--no-shape", action="store_true", help="with --ollama: don't hold it to the shape of the answer")
    args = ask.parse_args(argv)
    if args.ollama and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)  # each look at once, also into a file
    world, problems = read(args.world)
    if not world:
        print("This world can't be started yet:\n" + "\n".join(f"- {line}" for line in problems))
        return 1
    for hint in world.hints:
        print("Hint:", hint)
    with tempfile.TemporaryDirectory(prefix="worlds-rehearsal-") as folder:
        clock = pretend.Clock(_midday(args.zone))
        ledger = store.Store(Path(folder) / "world.db", safe=False)
        living.begin(ledger, world, clock(), "story", args.zone)
        mind = Ollama(args.ollama, not args.no_shape) if args.ollama else pretend.Dice(args.seed, args.seconds)
        mind.narrow = args.page == "small" if args.page else getattr(mind, "narrow", False)
        limits = {"thoughts_a_day": args.thoughts, "tokens_a_day": None, "pace": args.pace}
        life = living.Life(ledger, None, mind, pretend.Rooms(Path(folder) / "rooms"), clock, {"limits": limits})
        try:
            (_with_a_real_one if args.ollama else _with_dice)(life, clock, args)
        finally:
            ledger.close()
    return 0


def _midday(zone):
    """Today at noon there, so that the rehearsal doesn't depend on the hour in which it's done."""
    return int(
        datetime.now(living.steps.zone_of(zone)).replace(hour=12, minute=0, second=0, microsecond=0).timestamp() * 1000
    )


# == With dice ==


def _with_dice(life, clock, args):
    began, told = time.time(), 0
    print(f"{life.world.title}, {args.days:g} days, at most {args.thoughts} thoughts a day, {args.pace}\n")
    nights = [_morning_table(life)]
    left = args.days * 24 * 3600
    while left > 0:
        pretend.live(life, clock, min(left, 24 * 3600), step=30)
        left -= 24 * 3600
        nights.append(_morning_table(life))
        if args.story:
            told = _tell(life, told)
    _print_days(life, nights)
    _print_sums(life)
    print(f"\n{life.mind.asked} thoughts in all, played in {time.time() - began:.0f} seconds.")


def _tell(life, after):
    with life.store.read() as db:
        for row in db.execute("SELECT * FROM event WHERE id>? ORDER BY id", (after,)).fetchall():
            said = f" \"{row['said'][:100]}\"" if row["said"] else ""
            print(f"  {row['clock']} {row['words']}{said}")
            after = row["id"]
    print()
    return after


def _morning_table(life):
    now = picture.picture(life)
    return {
        "clock": now["clock"],
        "day": now["day"],
        "thoughts": now["ai"]["today"]["thoughts"],
        "people": {one["id"]: one for one in now["people"]},
    }


def _print_days(life, days):
    names = list(life.world.people)
    print('What everybody has: money, energy, and nights of rent they owe. "out" means that the room is gone.')
    print("  ".join(["day clock"] + [f"{life.world.people[who].name[:16]:>16}" for who in names]))
    with life.store.read() as db:
        out = {row["id"] for row in db.execute("SELECT id FROM person WHERE has_room=0")}
    for n, day in enumerate(days):
        cells = []
        for who in names:
            one = day["people"][who]
            owes = (
                ""
                if not one["rent"]["unpaid_nights"]
                else " out" if n == len(days) - 1 and who in out else f" -{one['rent']['unpaid_nights']}"
            )
            cells.append(f"{one['purse']:,} e{one['energy']}{owes}".rjust(16))
        print("  ".join([f"{day['day']:>3} {day['clock']}"] + cells))


def _print_sums(life):
    with life.store.read() as db:
        print("\nThoughts for each day, and how many of them did nothing or failed:")
        for row in db.execute(
            "SELECT day, sum(max(tries,1)) AS n, sum(seconds) AS s, sum(state='failed') AS bad FROM look GROUP BY day"
        ):
            empty = db.execute(
                "SELECT count(*) FROM look l WHERE day=? AND state='done' AND NOT EXISTS (SELECT 1 FROM step WHERE"
                " look=l.id AND state='ok')",
                (row["day"],),
            ).fetchone()[0]
            print(
                f"  day {row['day']}: {row['n']} thoughts, {row['s'] / 60:.0f} minutes of thinking, {empty} did"
                f" nothing, {row['bad']} failed"
            )
        print("\nWhere the money came from and went to, for each person and day:")
        days = max(1, (life.t() - life.living["began_t"]) / HOUR / 24)
        for who, one in life.world.people.items():
            sums = db.execute(
                "SELECT what,sum(coins) AS c FROM line JOIN entry ON entry.id=entry WHERE account=? AND what<>'start'"
                " GROUP BY what ORDER BY c DESC",
                (f"purse:{who}",),
            ).fetchall()
            print(f"  {one.name}: " + ", ".join(f"{row['what']} {row['c'] / days:+.0f}" for row in sums))
        print("\nWhat was done, and how often it was refused:")
        for row in db.execute(
            "SELECT op,sum(state='ok') AS ok,sum(state<>'ok') AS no FROM step GROUP BY op ORDER BY ok DESC"
        ):
            print(f"  {row['op']}: {row['ok']}" + (f", refused {row['no']}" if row["no"] else ""))
        print("\nThe most frequent refusals:")
        for row in db.execute(
            "SELECT op,said,count(*) AS n FROM step WHERE state<>'ok' GROUP BY op,substr(said,1,24) ORDER BY n DESC"
            " LIMIT 6"
        ):
            print(f"  {row['n']} times {row['op']}: {row['said'][:110]}")
        faults = store.audit(db)
        print("\nThe money adds up." if not faults else "\nTHE MONEY DOESN'T ADD UP: " + "; ".join(faults))


# == With a real AI ==


class Ollama:
    """The shortest way to a model, only for rehearsals. The real one goes through OpenClaw and the meter."""

    def __init__(self, model, shaped=True):
        self.model, self.shaped, self.asked, self.last = model, shaped, 0, {}
        self.address = os.environ.get("AW_OLLAMA", "http://127.0.0.1:11434").rstrip("/")
        self.narrow = speak.Ollama(self.address).is_small(model)

    def think(self, who, look, system, user, shape, urgent=False):
        self.asked += 1
        body = {
            "model": self.model,
            "stream": False,
            "think": False,
            "keep_alive": "10m",
            "options": {"num_ctx": 4096, "num_predict": 500, "temperature": 0.8},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        if self.shaped:
            body["format"] = shape
        began = time.time()
        try:
            request = urllib.request.Request(
                self.address + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(request, timeout=600) as answer:
                got = json.load(answer)
        except (OSError, ValueError) as wrong:
            raise pretend.Trouble("gone", f"Ollama didn't answer: {wrong}") from wrong
        self.last = {"system": system, "user": user, "text": got["message"]["content"]}
        return pretend.Thought(
            got["message"]["content"],
            got.get("prompt_eval_count", 0),
            got.get("eval_count", 0),
            time.time() - began,
            self.model,
        )


def _with_a_real_one(life, clock, args):
    told, shown = 0, set()
    while life.mind.asked < args.looks:
        for who in life.tick():
            before, began = life.mind.asked, time.time()
            life.look(who)
            clock.turn(time.time() - began)
            if life.held:
                print(life.held["words"])
                return
            if life.mind.asked == before:
                continue
            if who not in shown:
                print(f"\n{'=' * 30} {life.world.people[who].name} is\n{life.mind.last['system']}")
                shown.add(who)
            _show_look(life, who)
            told = _tell(life, told)
            if life.mind.asked >= args.looks:
                break
        clock.turn(5)
    _print_sums(life)


def _show_look(life, who):
    with life.store.read() as db:
        look = db.execute("SELECT * FROM look WHERE who=? ORDER BY n DESC LIMIT 1", (who,)).fetchone()
        steps = db.execute("SELECT * FROM step WHERE look=? ORDER BY n", (look["id"],)).fetchall()
    print(
        f"\n{'-' * 30} {life.world.people[who].name} reads at {look['clock']}, because:"
        f" {look['why']}\n{life.mind.last['user']}"
    )
    print(
        f"\n{'-' * 12} and answers, {look['tokens_in']} tokens read, {look['tokens_out']} written,"
        f" {look['seconds']:.0f} seconds\n{life.mind.last['text']}\n"
    )
    if look["failed"]:
        print("  FAILED:", look["failed"])
    for step in steps:
        print(f"  {step['op']}: {step['state']}, {step['said']}")


if __name__ == "__main__":
    sys.exit(main())
