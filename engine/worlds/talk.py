"""Speaking, texting, groups, and what people keep in mind about each other.

Who heard what is a fact of the ledger: a spoken line goes to everybody in the same place who is awake, a text to the
people in the chat, and nobody else ever sees it.
"""

from difflib import SequenceMatcher

from .places import asleep, here, in_place
from .reads import LAST, part, quoted
from .steps import KINDS, MINUTE, NAMES, Field, No, Offer, Step, Wake, add, crowd, cut, lately, listed, same

STRANGERS = "can't create group as the people in this group chat don't know each other"
QUICK = 10 * MINUTE  # a line that comes later than that begins another conversation
LONG = 40 * MINUTE  # and what is older than that doesn't count any more
QUICK_TURNS = 6  # after so many lines of one conversation nobody is woken by another one
GROUP_TURNS = 8
SILENCE = 2 * MINUTE  # so long nobody has said a word, then whoever looks up begins
UNANSWERED = 2  # texts or sentences in a row, then it's the others' turn
GROUPS_EACH = 3
CHATS_SHOWN = 3  # with something new in them, at one look
KEPT = 3  # things somebody keeps in mind about one person
AGAIN = 24 * 60 * MINUTE  # how long a sentence isn't said again
NODS = (
    "ok okay k kk fine sure yes yeah yep alright allright right good great cool nice noted understood got it hm hmm"
    " haha ha lol thanks thank you thx bye goodbye good night see you so and too all then well very much i will do that"
).split()


# == Nobody says the same thing twice ==


def fresh(m, say):
    """Refuses a sentence they have said or texted before, and one that only repeats the last thing somebody told
    them."""
    mine, since = same(say), m.now.t - AGAIN
    said = m.db.execute(
        "SELECT clock,say,t FROM message WHERE who=? AND t>? UNION ALL SELECT clock,said,t FROM event WHERE kind='say'"
        " AND who=? AND t>? ORDER BY t DESC LIMIT 40",
        (m.who, since, m.who, since),
    ).fetchall()
    for n, row in enumerate(said):
        if _alike(mine, same(row["say"]), n < 12):
            raise No(
                f"You said that already at {row['clock']}: {quoted(row['say'])} Say something new, or do something"
                " else."
            )
    heard = m.db.execute(
        "SELECT m.say FROM message m JOIN member b ON b.chat=m.chat AND b.who=? WHERE m.who<>? AND b.gone IS NULL "
        "ORDER BY m.id DESC LIMIT 3",
        (m.who, m.who),
    ).fetchall()
    heard += m.db.execute(
        "SELECT said FROM news WHERE who=? AND kind='heard' AND by<>? ORDER BY id DESC LIMIT 3", (m.who, m.who)
    ).fetchall()
    if len(mine) > 12 and any(_alike(mine, same(row[0]), True) for row in heard):
        raise No("That's what somebody else just said. Say it your own way, or something new.")


def _alike(one, other, closely):
    if one == other:
        return True
    if not closely or min(len(one), len(other)) < 16:
        return False
    match = SequenceMatcher(None, one, other, autojunk=False)
    return match.real_quick_ratio() > 0.9 and match.quick_ratio() > 0.9 and match.ratio() > 0.9


def only_nods(say):
    """ "ok.", "good night", "haha thanks": polite, and no reason for anybody to answer."""
    words = [same(word) for word in say.split()]
    return len(words) < 6 and "?" not in say and all(not word or word in NODS for word in words)


def _mentioned(m, say, among):
    """Whose name is in the sentence."""
    words = {same(word) for word in say.replace("'", " ").replace("’", " ").split()}
    return [one for one in among if same(m.name(one).split()[0]) in words or same(m.name(one)) in words]


# == say ==


def _unheard(m, place):
    """How many sentences in a row somebody has said here without anybody else speaking."""
    rows = m.db.execute(
        "SELECT who FROM event WHERE kind='say' AND place=? AND t>? ORDER BY id DESC LIMIT ?",
        (place, m.now.t - QUICK, UNANSWERED),
    ).fetchall()
    return len(rows) if all(row[0] == m.who for row in rows) else 0


def _offer_say(m):
    ears = [one for one in here(m) if not asleep(m, one)]
    if not ears or _unheard(m, m.row()["place"]) >= UNANSWERED:
        return None
    last = newest(m)
    found = outside(m)
    spoken = last and last["chat"] is None and not only_nods(last["said"])
    answer = spoken and _quick_lines(m, m.row()["place"]) < _turns(ears)
    return Offer(
        f"{'answer ' + m.name(last['who']) + ', or speak' if answer else 'speak'}. {crowd(m.name(one) for one in ears)}"
        " can hear it.",
        {},
        96 if answer else 88 if found else 85 if _has_to_begin(m) else 56,
    )


def _has_to_begin(m):
    """Somebody has to say something now and then, or they all work side by side without a word."""
    last = m.db.execute("SELECT t FROM event WHERE kind IN ('say','text') ORDER BY id DESC LIMIT 1").fetchone()
    return (not last or m.now.t - last["t"] > SILENCE) and not {"say", "text"} & set(lately(m))


def outside(m):
    """What has just come to them from the watcher, a note or money, as {kind, words, said, t}, or None."""
    return m.db.execute(
        "SELECT kind,words,said,t FROM news WHERE who=? AND id>? AND kind IN ('note','gift') ORDER BY id DESC LIMIT 1",
        (m.who, m.row()["read_news"]),
    ).fetchone()


def newest(m):
    """The last line somebody said or texted to them that they haven't seen yet, as {who, t, said, chat}, or None. For
    a small AI, which answers one after the other, it's the one whose turn it is."""
    texted = m.db.execute(  # CROSS JOIN: begin with their few chats, and not with every text there ever was
        "SELECT max(x.id),x.t,x.who,x.say AS said,x.chat FROM member b CROSS JOIN message x ON b.chat=x.chat WHERE"
        " b.who=? AND b.gone IS NULL AND x.id>b.read_message AND x.who<>b.who GROUP BY x.chat",
        (m.who,),
    ).fetchall()
    spoken = m.db.execute(
        "SELECT t,by AS who,said,NULL AS chat FROM news WHERE who=? AND id>? AND kind='heard' AND by<>? ORDER BY id"
        " DESC LIMIT 1",
        (m.who, m.row()["read_news"], m.who),
    ).fetchone()
    rows = [*texted, *([spoken] if spoken else [])]
    if not m.narrow:
        return max(rows, key=lambda row: row["t"], default=None)
    if outside(m):
        return None
    waiting = {None, *_waiting(m)}

    def turn(row):
        group = row["chat"] is not None and "+" not in row["chat"]
        return row["chat"] not in waiting, only_nods(row["said"]), group, row["t"]

    return min(rows, key=turn, default=None)


def _waiting(m):
    """The chats that woke them."""
    rows = m.db.execute("SELECT ref FROM wake WHERE who=? AND reason='text' AND due<=?", (m.who, m.now.t))
    return [row[0] for row in rows]


def later(m):
    """The chats they look at next time, so that nobody's question is lost: there is room for the three newest. A small
    AI gets one thing at a time, so for it that's also every chat whose turn it isn't now."""
    new, last, wait = unread(m), newest(m), []
    if m.narrow:
        wait = [chat for chat in _waiting(m) if chat in new and not (last and chat == last["chat"])]
    return wait + [chat for chat in new if chat not in wait][:-CHATS_SHOWN]


def _in_a_row(m, times):
    """How many lines one conversation has had so far. times: of its lines, the newest first."""
    count, after = 0, m.now.t
    for (t,) in times:
        if after - t > QUICK or m.now.t - t > LONG:
            break
        count, after = count + 1, t
    return count


def _turns(ears):
    return QUICK_TURNS if len(ears) == 1 else GROUP_TURNS


def _quick_lines(m, place):
    """How long they have been talking here."""
    return _in_a_row(
        m,
        m.db.execute("SELECT t FROM event WHERE kind='say' AND place=? ORDER BY id DESC LIMIT ?", (place, GROUP_TURNS)),
    )


def _say(m, say):
    place = m.row()["place"]
    ears = [one for one in here(m) if not asleep(m, one)]
    if not ears:
        raise No("Nobody is here to hear it.")
    if _unheard(m, place) >= UNANSWERED:
        raise No("You've said two things and nobody has answered. Let them.")
    fresh(m, say)
    lines = _quick_lines(m, place)
    m.event(
        "say",
        (
            f"{m.me.name} spoke to {listed(m.name(one) for one in ears)}."
            if len(ears) < 3
            else f"{m.me.name} spoke {in_place(m.world, place, False)}."
        ),
        m.who,
        to=ears[0] if len(ears) == 1 else None,
        place=place,
        said=say,
    )
    m.tell(m.who, "heard", "you said", said=say, by=m.who)
    for one in ears:
        m.tell(one, "heard", f"{m.me.name} said", said=say, by=m.who)
    if lines < _turns(ears) and not only_nods(say):
        for n, one in enumerate(_who_reacts(m, say, ears)):
            m.wake(one, "heard", m.chance(f"{m.key}|{one}").uniform(2, 8) + 6 * n, place)
    return f"You said it. {crowd(m.name(one) for one in ears)} heard it."


def _who_reacts(m, say, ears):
    """Those who were called by name. Else the one who has been quiet longest: when everybody jumped at every
    sentence, nobody would ever get anything else done."""
    called_by_name = _mentioned(m, say, ears)
    if called_by_name:
        return called_by_name[:3]
    return [min(ears, key=lambda one: (m.row(one)["looked"], one))]


# == Chats ==


def between_two(one, other):
    return "+".join(sorted((one, other)))


def members(m, chat):
    return [
        row[0] for row in m.db.execute("SELECT who FROM member WHERE chat=? AND gone IS NULL ORDER BY who", (chat,))
    ]


def _groups(m, who=None):
    return {
        row["id"]: row["name"]
        for row in m.db.execute(
            "SELECT id,name FROM chat JOIN member ON chat=id WHERE who=? AND gone IS NULL AND closed IS NULL AND name"
            " IS NOT NULL ORDER BY id",
            (who or m.who,),
        )
    }


def _friends(m):
    return {one: m.name(one) for one in m.me.knows if m.world.know(m.who, one)}


NAMES["chat"] = lambda m: {**_friends(m), **_groups(m)}
KINDS["chat"] = "person or group you can text"
NAMES["group"] = _groups
KINDS["group"] = "group you are in"
NAMES["friend"] = _friends
KINDS["friend"] = "person you know"


def _waiting_for(m, chat):
    """How many texts in a row somebody has sent into a chat without an answer."""
    rows = m.db.execute(
        "SELECT who FROM message WHERE chat=? AND t>? ORDER BY id DESC LIMIT ?",
        (chat, m.now.t - 180 * MINUTE, UNANSWERED),
    ).fetchall()
    return len(rows) if all(row[0] == m.who for row in rows) else 0


def _room(m, to):
    return between_two(m.who, to) if to in m.world.people else to


def _offer_text(m):
    most = 1 if m.narrow else UNANSWERED
    there = {to: name for to, name in NAMES["chat"](m).items() if _waiting_for(m, _room(m, to)) < most}
    if not there:
        return None
    last = newest(m)
    to = last and last["chat"] and (last["who"] if "+" in last["chat"] else last["chat"])
    if to not in there or only_nods(last["said"]) or _quick_texts(m, last["chat"]) >= _turns_in(last["chat"]):
        return _offer_new_text(m, there)
    if m.narrow:
        return Offer(f"answer {_called(m, to, there[to])}.", {"to": [there[to]]}, 96, True)
    called = {one: _called(m, one, name) for one, name in there.items()}
    others = {one: name for one, name in there.items() if one != to}
    line = f"answer {called.pop(to)}" + (f", or write to {crowd(called.values(), 'or')}." if called else ".")
    return Offer(line, {"to": [there[to], *others.values()]}, 96, True)


def _offer_new_text(m, there):
    """To begin with something new. A small AI likes the first name best, so the first is another one every time, and
    nobody it has just had a long talk with."""
    names = list(there)
    m.chance(f"{m.key}|names").shuffle(names)
    if m.narrow:
        names = [to for to in names if _quick_texts(m, _room(m, to)) < _turns_in(_room(m, to)) - 1] or names
    line = f"write to {crowd((_called(m, to, there[to]) for to in names), 'or')}"
    found = outside(m)
    if found:
        about = "the note" if found["kind"] == "note" else "the money"
        return Offer(f"{line}, about {about} perhaps.", {"to": [there[to] for to in names]}, 90)
    return Offer(f"{line}.", {"to": [there[to] for to in names]}, 86 if _has_to_begin(m) else 50)


def _called(m, to, name):
    return name if to in m.world.people else f"the group {name}"


def _turns_in(chat):
    return QUICK_TURNS if "+" in chat else GROUP_TURNS


def _quick_texts(m, chat):
    rows = m.db.execute("SELECT t FROM message WHERE chat=? ORDER BY id DESC LIMIT ?", (chat, GROUP_TURNS))
    return _in_a_row(m, rows)


def _text(m, to, say):
    chat = _room(m, to)
    if _waiting_for(m, chat) >= UNANSWERED:
        raise No(f"You've sent {_name(m, chat)} two texts already and there's no answer yet. Give it time.")
    fresh(m, say)
    deliver(m, chat, say)
    return f"You texted {_name(m, chat)}."


def _other(m, chat):
    return next(one for one in chat.split("+") if one != m.who)


def _name(m, chat):
    """What somebody calls a chat: the other one's name, or the group's."""
    row = m.db.execute("SELECT name FROM chat WHERE id=?", (chat,)).fetchone()
    return row["name"] if row and row["name"] else m.name(_other(m, chat))


def deliver(m, chat, say):
    """Puts a text into a chat and wakes who should hear of it."""
    if not m.db.execute("SELECT 1 FROM chat WHERE id=?", (chat,)).fetchone():
        m.db.execute("INSERT INTO chat(id,made) VALUES(?,?)", (chat, m.now.at))
        m.db.executemany("INSERT INTO member(chat,who) VALUES(?,?)", [(chat, one) for one in chat.split("+")])
    group = "+" not in chat
    lines = _quick_texts(m, chat)
    message = m.db.execute(
        "INSERT INTO message(chat,who,at,t,clock,say) VALUES(?,?,?,?,?,?)",
        (chat, m.who, m.now.at, m.now.t, m.now.clock, say),
    ).lastrowid
    others = [one for one in members(m, chat) if one != m.who]
    m.event("text", f"{m.me.name} texted {_name(m, chat)}.", m.who, to=chat if group else others[0], said=say)
    if lines >= _turns_in(chat) or only_nods(say):
        return  # they've been at it for a while, or there is nothing to answer. The phone stays in the pocket
    for n, one in enumerate(_who_reacts(m, say, others) if group else others):
        m.wake(one, "text", m.chance(f"{message}|{one}").uniform(3, 12) + 8 * n, chat)


# == Groups ==


def _offer_group(m):
    if m.narrow and len(_groups(m)) > 1:
        return None  # it would open one after the other
    friends = {one: name for one, name in _friends(m).items() if len(_groups(m, one)) < GROUPS_EACH}
    if len(_groups(m)) >= GROUPS_EACH or not any(m.world.know(a, b) for a in friends for b in friends if a != b):
        return None
    return Offer(
        "open a group chat with at least two people, who all have to know each other.",
        {"who": list(friends.values())},
        12,
    )


def make_group(m, name, who):
    group = [m.who, *(one for one in who if one != m.who)]
    if len(group) < 3:
        raise No("A group needs at least two others.")
    if not m.world.all_know(group):
        raise No(STRANGERS)
    people = [called for human in m.world.people.values() for called in (human.name, human.name.split()[0])]
    if same(name) in {same(called) for called in [*people, *_all_groups(m)]}:
        raise No(f"A group can't be called {name}, that name is taken.")
    full = next((one for one in group if len(_groups(m, one)) >= GROUPS_EACH), None)
    if full:
        raise No(f"{'You are' if full == m.who else m.name(full) + ' is'} in {GROUPS_EACH} groups already.")
    chat = open_group(m, name, group)
    others = listed(m.name(one) for one in group[1:])
    m.event("chat", f"{m.me.name} made a group called {name} with {others}.", m.who, to=chat)
    for one in group[1:]:
        rest = listed(["you", *(m.name(other) for other in group[1:] if other != one)])
        m.tell(one, "chat", f"{m.me.name} made a group called {name} with {rest}.", by=m.who)
    return f"The group {name} is there: you, {others}."


def _all_groups(m):
    return [row[0] for row in m.db.execute("SELECT name FROM chat WHERE name IS NOT NULL AND closed IS NULL")]


def open_group(m, name, group):
    chat = f"g{m.db.execute('SELECT count(*) FROM chat WHERE name IS NOT NULL').fetchone()[0] + 1}"
    m.db.execute("INSERT INTO chat(id,name,made) VALUES(?,?,?)", (chat, name, m.now.at))
    m.db.executemany("INSERT INTO member(chat,who) VALUES(?,?)", [(chat, one) for one in group])
    return chat


def _offer_leave(m):
    groups = {} if m.narrow else _groups(m)  # there is no way back in, and a small AI presses any button
    return (
        Offer(f"leave the group {listed(groups.values(), 'or')} for good.", {"chat": list(groups.values())}, 4)
        if groups
        else None
    )


def _leave(m, chat):
    name = _groups(m)[chat]
    m.db.execute("UPDATE member SET gone=? WHERE chat=? AND who=?", (m.now.at, chat, m.who))
    left = members(m, chat)
    closed = len(left) < 3
    if closed:
        m.db.execute("UPDATE chat SET closed=? WHERE id=?", (m.now.at, chat))
    more = " With so few people left the group is closed." if closed else ""
    for one in left:
        m.tell(one, "chat", f"{m.me.name} left the group {name}.{more}", by=m.who)
    m.event("chat", f"{m.me.name} left the group {name}.{more}", m.who, to=chat)
    return f"You left {name}."


# == remember ==


def _offer_remember(m):
    known = list(dict.fromkeys([*m.me.knows, *here(m)]))
    if not known:
        return None
    return Offer("keep one thing about somebody in mind for good.", {"about": [m.name(one) for one in known]}, 30)


def _remember(m, about, note):
    notes = m.db.execute(
        "SELECT id,note FROM memory WHERE who=? AND about=? ORDER BY id DESC", (m.who, about)
    ).fetchall()
    if any(_alike(same(note), same(row["note"]), True) for row in notes):
        raise No(f"You have that about {m.name(about)} in mind already.")
    for row in notes[KEPT - 1 :]:
        m.db.execute("DELETE FROM memory WHERE id=?", (row["id"],))
    m.db.execute("INSERT INTO memory(who,about,note,at,t) VALUES(?,?,?,?,?)", (m.who, about, note, m.now.at, m.now.t))
    return f"You keep that about {m.name(about)} in mind."


add(
    Step("say", {"say": Field("words", 200)}, _offer_say, _say),
    Step("text", {"to": Field("chat"), "say": Field("words", 200)}, _offer_text, _text),
    Step("make_group", {"name": Field("words", 30), "who": Field("friend", many=True)}, _offer_group, make_group),
    Step("leave_group", {"chat": Field("group")}, _offer_leave, _leave),
    Step("remember", {"about": Field("person"), "note": Field("words", 140)}, _offer_remember, _remember),
    Wake("text", "You looked at your phone."),
    Wake("heard"),
    Wake("note", "A note from outside came for you.", urgent=True, sleepers=True),
)


# == Parts of the page ==


@part("facts", order=10, rank=36, title="What you know", quiet=True)
def _facts(m):
    rows = m.db.execute("SELECT what FROM fact WHERE who=? ORDER BY n", (m.who,)).fetchall()
    for n, row in enumerate(rows):
        yield (73 if n < 3 else 55) - n * 0.1, f"- {row['what']}"
    if rows:
        yield 54, "- What you know is yours: keep it, hint at it, or tell one person."


@part("memory", order=12, rank=40, title="What you keep in mind")
def _memory(m):
    around = set(here(m)) | {
        row[0]
        for row in m.db.execute(
            "SELECT b.who FROM member a JOIN member b ON b.chat=a.chat WHERE a.who=? AND (SELECT t FROM message WHERE"
            " chat=a.chat ORDER BY id DESC LIMIT 1)>?",
            (m.who, m.now.t - 60 * MINUTE),
        )
    }
    rows = m.db.execute("SELECT about,note FROM memory WHERE who=? ORDER BY id DESC LIMIT 12", (m.who,)).fetchall()
    for row in reversed(rows):
        yield 44 if row["about"] in around else 28, f"- About {m.name(row['about'])}: {row['note']}"


def unread(m):
    """{chat: how many texts they haven't seen}, the longest waiting last."""
    return {
        row[0]: row[1]
        for row in m.db.execute(
            "SELECT x.chat,count(*),max(x.id) AS newest FROM member b CROSS JOIN message x ON b.chat=x.chat WHERE"
            " b.who=? AND b.gone IS NULL AND x.id>b.read_message AND x.who<>b.who GROUP BY x.chat ORDER BY newest",
            (m.who,),
        )
    }


def _thread(m, chat, lines, rank):
    """One chat as it looks on the phone, the newest at the bottom."""
    seen = m.db.execute("SELECT read_message FROM member WHERE chat=? AND who=?", (chat, m.who)).fetchone()[0]
    rows = m.db.execute("SELECT * FROM message WHERE chat=? ORDER BY id DESC LIMIT ?", (chat, lines)).fetchall()[::-1]
    group = "+" not in chat
    title = (
        f"Group {_name(m, chat)}, with {crowd(m.name(one) for one in members(m, chat) if one != m.who)}"
        if group
        else f"Your texts with {_name(m, chat)}"
    )
    texts = []
    for row in rows:
        mine = row["who"] == m.who
        new = not mine and row["id"] > seen
        texts.append((
            new,
            f"{'New, ' if new else ''}{_ago(m, row)} {'you' if mine else m.name(row['who'])}: {quoted(row['say'])}",
        ))
    if rows and rows[-1]["who"] == m.who and not group:
        texts.append((False, f"{_name(m, chat)} hasn't answered yet."))
    if not any(new for new, _ in texts):  # all or nothing, a title alone helps nobody
        yield rank, "\n".join([title, *(text for _, text in texts)])
        return
    yield rank + 7, title
    for n, (new, text) in enumerate(texts):
        yield rank + (6 if new else -8) + n * 0.1, text


def _ago(m, row):
    days = (m.now.t - row["t"]) // (24 * 60 * MINUTE)
    return f"{row['clock']}" if not days else f"yesterday {row['clock']}" if days == 1 else f"{days} days ago"


@part("old_chats", order=30, rank=50)
def _old_chats(m):
    """The last lines of a chat in which nothing is new, so that nobody asks what was answered an hour ago."""
    new = unread(m)
    if m.narrow and newest(m):
        return
    rows = m.db.execute(
        "SELECT x.chat,x.id AS newest,x.t FROM member b CROSS JOIN message x ON x.id=(SELECT max(id) FROM message WHERE"
        " chat=b.chat) WHERE b.who=? AND b.gone IS NULL ORDER BY newest DESC LIMIT 5",
        (m.who,),
    ).fetchall()
    old = [row for row in rows if row["chat"] not in new and row["t"] > m.now.t - 12 * 60 * MINUTE]
    for row in old[: 1 if m.narrow else 2][::-1]:
        yield from _thread(m, row["chat"], 3, 50)


@part("heard", order=70, rank=80, title="Around you", quiet=True)
def _heard(m):
    """What was said and what happened to them. Their own words stand between, so that it reads as one conversation."""
    seen = m.row()["read_news"]
    rows = m.db.execute(
        "SELECT * FROM news WHERE who=? AND t>? ORDER BY id DESC LIMIT 12", (m.who, m.now.t - 14 * 60 * MINUTE)
    ).fetchall()
    rows = [row for n, row in enumerate(rows) if row["id"] > seen or n < 5 and row["t"] > m.now.t - 30 * MINUTE][::-1]
    for n, row in enumerate(rows):
        new = row["id"] > seen and row["by"] != m.who
        words = f"{row['words'].rstrip('.:')}: {quoted(row['said'])}" if row["said"] else row["words"]
        rank = 60 if not new else 74 if row["kind"] == "go" else 90
        yield rank + n * 0.1, f"{'New, ' if new and row['kind'] != 'go' else ''}{m.clock(row['t'])} {words}"


@part("new_chats", order=74, rank=84)
def _new_chats(m):
    new, wait = unread(m), later(m)
    if m.narrow and outside(m):
        return
    for chat in [chat for chat in new if chat not in wait]:
        yield from _thread(m, chat, min(6, new[chat] + 3), 84)


@part("newest", order=LAST, rank=99)
def _newest(m):
    """The last thing that was said to them stands alone at the very end. Small AIs overlook it anywhere else."""
    row, found = newest(m), outside(m)
    if found and m.narrow:
        yield f"{found['words'].rstrip('.')}{': ' + quoted(cut(found['said'], 160)) if found['said'] else '.'}"
    elif row:
        when = "just " if m.now.t - row["t"] < QUICK else ""
        at = "" if when else f" at {m.clock(row['t'])}"
        how = (
            f"said{at}"
            if row["chat"] is None
            else f"texted {'you' if '+' in row['chat'] else 'the group ' + _name(m, row['chat'])}{at}"
        )
        yield f"{m.name(row['who'])} {when}{how}: {quoted(cut(row['said'], 160))}"
