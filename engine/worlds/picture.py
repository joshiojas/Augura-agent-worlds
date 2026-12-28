"""What the page shows of a living world. The shapes are Picture, PersonMore and Message in page/src/types.ts, and a
test compares them.

Nothing in here writes, and nothing in here waits for a person, a thought or a room for long.
"""

import json
import re

from . import jobs, money, places, steps
from .steps import ACTIVITIES

FEED, CHAT, DIARY, MONEY, TROUBLE, OLD_JOBS, OLD_CHATS = 120, 40, 200, 200, 40, 20, 5
SLOW_SECONDS = 45


def picture(life):
    """The whole Picture, one moment of the ledger."""
    world, now, still = life.world, life.when(), life.why_still()
    with life.store.read() as db:
        m = life.moment(db, t=now.t)
        return {
            "world": {
                "id": world.id,
                "title": world.title,
                "line": world.line,
                "scene": world.scene,
                "money": {"sign": world.money.sign, "one": world.money.one, "many": world.money.many},
            },
            "clock": now.clock,
            "clock_ahead": now.t - now.at,
            "zone": life.living["zone"],
            "day": now.day,
            "night": places.night(m),
            "paused": still,
            "ai": _ai(life, db, now),
            "people": [_person(life, m.of(who), still) for who in world.people],
            "places": [
                _without_none({"id": one.id, "name": one.name, "line": one.line or None, "private": one.private})
                for one in world.places.values()
            ],
            "feed": [
                _event(life, row)
                for row in db.execute("SELECT * FROM event ORDER BY id DESC LIMIT ?", (FEED,)).fetchall()[::-1]
            ],
            "chats": _chats(life, db),
            "jobs": _jobs(db),
            "shop": [
                {"id": one.id, "name": one.name, "price": one.price, "energy": one.energy, "at": one.at}
                for one in world.shop.values()
            ],
        }


def _without_none(thing):
    """A field that may be missing is missing, and not null."""
    return {key: value for key, value in thing.items() if value is not None}


def _ai(life, db, now):
    """The mind counts better than the ledger, because it also knows the thoughts that came to nothing."""
    held = life.held
    if callable(getattr(life.mind, "ai", None)):
        found = life.mind.ai()
        return {**found, "state": "gone", "trouble": held["words"]} if held and held["why"] == "ai" else found
    thoughts, tokens, cost = db.execute(
        "SELECT coalesce(sum(tries),0),coalesce(sum(tokens_in+tokens_out),0),sum(cost) FROM look WHERE day=?",
        (now.day,),
    ).fetchone()
    last = db.execute("SELECT seconds,tries FROM look WHERE state='done' ORDER BY t DESC LIMIT 5").fetchall()
    seconds = round(sum(row["seconds"] / max(1, row["tries"]) for row in last) / len(last), 1) if last else None
    state = "gone" if held and held["why"] == "ai" else "slow" if life.slow or (seconds or 0) > SLOW_SECONDS else "fine"
    return _without_none({"words": _which_ai(life), "state": state, "trouble": held["words"] if held else None}) | {
        "seconds": seconds,
        "today": {"thoughts": thoughts, "tokens": tokens, "cost": cost},
    }


def _which_ai(life):
    words = getattr(life.mind, "words", None)
    words = words() if callable(words) else words
    if words:
        return str(words)
    chosen = life.settings.get("ai") if isinstance(life.settings, dict) else getattr(life.settings, "ai", None)
    chosen = chosen if isinstance(chosen, dict) else {}
    return chosen.get("words") or (
        chosen.get("model", "an AI") + (" on this computer" if chosen.get("kind") == "ollama" else "")
    )


def _person(life, m, still):
    row, one, activity = m.row(), m.me, None
    activity = ACTIVITIES[row["activity"]]
    earned, spent = m.db.execute(
        "SELECT coalesce(sum(CASE WHEN coins>0 THEN coins END),0), coalesce(-sum(CASE WHEN coins<0 THEN coins END),0) "
        "FROM line JOIN entry ON entry.id=entry WHERE account=? AND day=? AND what<>'start'",
        (f"purse:{one.id}", m.now.day),
    ).fetchone()
    thinking = one.id in life.looking and not still and activity.state != "asleep"
    return {
        "id": one.id,
        "name": one.name,
        "age": one.age,
        "role": one.role,
        "color": one.color,
        "at": row["place"],
        "state": "thinking" if thinking else activity.state,
        "doing": activity.words(m, row, json.loads(row["detail"])),
        "feeling": row["feeling"],
        "thought": row["thought"],
        "thought_at": row["thought_at"],
        "purse": money.purse(m),
        "earned_today": earned,
        "spent_today": spent,
        "energy": round(m.energy()),
        "rent": {
            "each_day": m.world.rent.each_day if m.world.rent else 0,
            "unpaid_nights": row["unpaid"],
            "room": bool(row["has_room"]),
        },
        "knows": [{"id": other, "line": line} for other, line in one.knows.items()],
        "about": one.about or _about(one.soul),
    }


def _about(soul):
    """The first lines of who somebody is."""
    text = " ".join(line.strip() for line in soul.splitlines() if line.strip() and not line.lstrip().startswith("#"))
    short = ""
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if short and len(short) + len(sentence) > 220:
            break
        short = f"{short} {sentence}".strip()
    return steps.cut(short, 260)


def _event(life, row):
    return _without_none({
        "id": row["id"],
        "at": row["at"],
        "clock": row["clock"],
        "day": life.when(row["t"]).day,
        "kind": row["kind"],
        "to": row["to_whom"],
        "place": row["place"],
        "words": row["words"],
        "said": row["said"],
    }) | {"who": row["who"]}


def _message(life, row):
    return {
        "id": row["id"],
        "at": row["at"],
        "clock": row["clock"],
        "day": life.when(row["t"]).day,
        "who": row["who"],
        "say": row["say"],
    }


def _chats(life, db):
    """The newest first. The groups that were closed last stay to be read."""
    found = []
    for chat in db.execute(
        "SELECT * FROM chat WHERE closed IS NULL OR id IN (SELECT id FROM chat WHERE closed IS NOT NULL ORDER BY closed"
        " DESC LIMIT ?)",
        (OLD_CHATS,),
    ).fetchall():
        rows = db.execute("SELECT * FROM message WHERE chat=? ORDER BY id DESC LIMIT ?", (chat["id"], CHAT)).fetchall()[
            ::-1
        ]
        who = (
            [row[0] for row in db.execute("SELECT who FROM member WHERE chat=? ORDER BY who", (chat["id"],))]
            if chat["closed"]
            else [
                row[0]
                for row in db.execute(
                    "SELECT who FROM member WHERE chat=? AND gone IS NULL ORDER BY who", (chat["id"],)
                )
            ]
        )
        found.append({
            "id": chat["id"],
            "name": chat["name"],
            "who": who,
            "last_at": rows[-1]["at"] if rows else chat["made"],
            "messages": [_message(life, row) for row in rows],
        })
    return sorted(found, key=lambda chat: -chat["last_at"])


def _jobs(db):
    rows = db.execute("SELECT * FROM job WHERE state IN ('open','taken','handed_in') ORDER BY n DESC").fetchall()
    rows += db.execute(
        "SELECT * FROM job WHERE state IN ('paid','taken_down') ORDER BY changed DESC LIMIT ?", (OLD_JOBS,)
    ).fetchall()
    return [
        _without_none(
            {"id": row["id"], "what": row["what"], "pay": row["pay"], "state": row["state"], "work": row["work"]}
        )
        | {
            "who": row["who"],
            "from": None if row["by"] in (jobs.WORLD, jobs.WATCHER) else row["by"],
            "waits_for_you": row["by"] == jobs.WATCHER and row["state"] == "handed_in",
        }
        for row in rows
    ]


def older(life, chat, before=None):
    """Up to 40 Messages of a chat, those before the one with this id. [] for a chat that isn't there."""
    with life.store.read() as db:
        return [
            _message(life, row)
            for row in db.execute(
                "SELECT * FROM message WHERE chat=? AND id<? ORDER BY id DESC LIMIT ?",
                (str(chat), before or 1 << 62, CHAT),
            ).fetchall()[::-1]
        ]


def person(life, who):
    """PersonMore, or None when nobody has this id."""
    if who not in life.world.people:
        return None
    with life.store.read() as db:
        m = life.moment(db, who)
        diary = db.execute(
            "SELECT at,clock,day,feeling,thought FROM look WHERE who=? AND state IN ('answered','done') ORDER BY n DESC"
            " LIMIT ?",
            (who, DIARY),
        ).fetchall()
        coins = db.execute(
            "SELECT at,clock,day,words,coins AS much,after AS left FROM line JOIN entry ON entry.id=entry WHERE"
            " account=? ORDER BY entry DESC LIMIT ?",
            (f"purse:{who}", MONEY),
        ).fetchall()
        notes = db.execute("SELECT about,note,at FROM memory WHERE who=? ORDER BY id DESC", (who,)).fetchall()
        trouble = db.execute(
            "SELECT s.at,s.clock,s.op,s.said FROM step s JOIN look l ON l.id=s.look WHERE l.who=? AND s.state IN"
            " ('no','cut_off') ORDER BY s.t DESC, s.n DESC LIMIT ?",
            (who, TROUBLE),
        ).fetchall()
    return {
        "id": who,
        "soul": m.me.soul,
        "diary": [dict(row) for row in diary],
        "money": [dict(row) for row in coins],
        "remembers": [dict(row) for row in notes],
        "files": _files(life, who),
        "trouble": [
            {"at": row["at"], "clock": row["clock"], "words": f"{row['op'].replace('_', ' ')}: {row['said']}"}
            for row in trouble
        ],
    }


def _files(life, who):
    rooms = life.rooms_now or life.rooms
    if not rooms or not life.world.people[who].can:
        return []
    try:
        return [{"name": one["name"], "bytes": one["bytes"], "changed": one["changed"]} for one in rooms.files(who)]
    except Exception:  # a room that is busy or gone must not keep the page from opening
        return []
