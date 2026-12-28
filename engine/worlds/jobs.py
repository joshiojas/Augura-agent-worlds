"""Work and jobs.

Work is what somebody does every day, at a place and in hours of its own, paid by the hour. A job is one thing to be
done, from the board: open -> taken -> handed_in -> paid, or taken_down. The first who takes a job has it.

Whose job it is decides who pays. A job from the world's own list pays at once, because nobody is there to look at it.
A job from a person is paid from the purse of whoever put it up, and that money lies ready from the first moment. A
job from the watcher waits for the watcher. What nobody looks at for a day counts as good.
"""

import re

from .money import purse
from .places import called, in_place
from .reads import barred, part, quoted
from .steps import ACTIVITIES, KINDS, MINUTE, NAMES, Activity, Daily, Field, No, Offer, Step, Wake, add, hhmm, same
from .store import balance, record
from .talk import newest, outside
from .world import between

DAY = 24 * 60 * MINUTE
TRIES = 3  # so often somebody can hand in something that is no work, then the job is free for others
POSTED_AT_ONCE = 2
ON_THE_PAGE = 3  # the oldest, so that every job has its turn
SHORTEST, LONGEST = 15, 180  # minutes of work in one go
WORLD, WATCHER = "world", "you"


# == Work ==


def shift(m):
    """How many minutes are left of the hours of work somebody is in, or 0."""
    for start, end in m.me.work.hours if m.me.work else ():
        if between(m.now.minute, start, end):
            return (end - m.now.minute) % 1440
    return 0


def busy_with(what):
    """ "serve chai" -> "serving chai"."""
    verb, _, rest = what.partition(" ")
    vowels = "aeiou"
    if verb.endswith("ing") and len(verb) > 5:
        done = verb
    elif verb.endswith("ie"):
        done = verb[:-2] + "ying"
    elif verb.endswith("e") and not verb.endswith(("ee", "oe", "ye")):
        done = verb[:-1] + "ing"
    elif (
        len(verb) > 2
        and verb[-1] not in vowels + "wxy"
        and verb[-2] in vowels
        and verb[-3] not in vowels
        and sum(letter in vowels for letter in verb) == 1
    ):
        done = verb + verb[-1] + "ing"
    else:
        done = verb + "ing"
    return f"{done} {rest}".strip()


def _offer_work(m):
    left, row, work = shift(m), m.row(), m.me.work
    if left < SHORTEST or row["activity"] == "work":
        return None
    there = "" if row["place"] == work.at else f"go to {called(m.world, work.at)} and "
    most = min(left, LONGEST)
    rent = m.world.rent.each_day if m.world.rent else 0
    return Offer(
        f"{there}{work.what}, for {m.world.money.words(work.pays_hour)} an hour, {SHORTEST} to {most} minutes. "
        "You can talk and text while you work.",
        {"minutes": (SHORTEST, most, min(most, 60))},
        86 if purse(m) < 2 * rent else 74,
    )


def _work(m, minutes):
    work, left = m.me.work, shift(m)
    if not work:
        raise No("You have no work of that kind. Look at the jobs on the board.")
    if m.row()["activity"] == "work":
        raise No("You are working already.")
    if left < SHORTEST:
        raise No(
            "Your hours are over."
            if left
            else "It's not one of your hours. You work "
            + ", ".join(f"from {hhmm(start)} to {hhmm(end)}" for start, end in work.hours)
            + "."
        )
    minutes = max(SHORTEST, min(minutes, left, LONGEST))
    if m.row()["place"] != work.at:
        m.finish(cut=True)
        m.db.execute("UPDATE person SET place=? WHERE id=?", (work.at, m.who))
    m.begin("work", m.now.t + minutes * MINUTE)
    m.event(
        "work",
        (
            f"{m.me.name} started to {work.what} {in_place(m.world, work.at, False)}."
            if not work.what.split()[0].endswith("ing")
            else f"{m.me.name} is {work.what} {in_place(m.world, work.at, False)}."
        ),
        m.who,
        place=work.at,
    )
    return f"You started to work, until {m.clock(m.now.t + minutes * MINUTE)}."


def _pay_work(m, row, detail, cut):
    work, money = m.me.work, m.world.money
    minutes = max(0, int((min(m.now.t, row["until"] or m.now.t) - row["since"]) // MINUTE))  # the clock can go back
    pay = work.pays_hour * minutes // 60
    if pay:
        record(
            m.db,
            m.now,
            f"work-{m.who}-{row['since']}",
            "work",
            {"outside:work": -pay, f"purse:{m.who}": pay},
            f"{minutes} minutes of work.",
        )
        m.event(
            "work",
            f"{m.me.name} worked for {minutes} minutes and earned {money.short(pay)}.",
            m.who,
            place=row["place"],
        )
        m.tell(m.who, "work", f"You worked for {minutes} minutes and earned {money.words(pay)}.")
    if not cut:
        m.wake(m.who, "work_done")


@part("work", order=68, rank=72)
def _work_line(m):
    work = m.me.work
    if not work or m.row()["activity"] == "work":
        return
    left, where = shift(m), in_place(m.world, work.at)
    if left:
        yield 80, f"Your work: {work.what} {where}. You could do that now, until {hhmm(m.now.minute + left)}."
        return
    start, end = min(work.hours, key=lambda span: (span[0] - m.now.minute) % 1440)
    yield 60, f"Your work: {work.what} {where}, next time from {hhmm(start)} to {hhmm(end)}."


# == The board ==


def put_up(m, what, pay, by, again=None):
    """A new job on the board. The caller has taken the money for it, if there is any to take."""
    n = m.db.execute("SELECT coalesce(max(n),0)+1 FROM job").fetchone()[0]
    m.db.execute(
        "INSERT INTO job(id,n,what,pay,by,state,changed,again) VALUES(?,?,?,?,?,'open',?,?)",
        (f"J{n}", n, what, pay, by, m.now.t, again),
    )
    return f"J{n}"


def _jobs(m, **like):
    where = " AND ".join(f"{key}=?" for key in like)
    return m.db.execute(f"SELECT * FROM job WHERE {where} ORDER BY n DESC", tuple(like.values())).fetchall()


def _change(m, job, state, **fields):
    names = "".join(f", {name}=?" for name in fields)
    m.db.execute(f"UPDATE job SET state=?, changed=?{names} WHERE id=?", (state, m.now.t, *fields.values(), job["id"]))


def free(m):
    """Who could take a job now: first those with nothing to do, and among them whoever looked up longest ago."""
    rows = m.db.execute(
        "SELECT id,activity FROM person WHERE id NOT IN (SELECT who FROM job WHERE state='taken') ORDER BY looked"
    ).fetchall()
    awake = [row for row in rows if ACTIVITIES[row["activity"]].alert]
    return [row["id"] for row in sorted(awake, key=lambda row: row["activity"] not in ("up", "rest"))]


def _open(m):
    """What somebody could take. The one they've just come across is the first, or all there is for a small AI."""
    jobs = [job for job in _jobs(m, state="open")[::-1] if _is_for(m, job)]
    seen = _just_seen(m)
    if any(job["id"] == seen for job in jobs):
        jobs.sort(key=lambda job: job["id"] != seen)
        return jobs[: 1 if m.narrow else ON_THE_PAGE]
    return jobs[:ON_THE_PAGE]


def _just_seen(m):
    row = m.db.execute(
        "SELECT ref FROM wake WHERE who=? AND reason='job' AND ref<>'' AND due<=? ORDER BY due DESC LIMIT 1",
        (m.who, m.now.t),
    ).fetchone()
    return row and row["ref"]


def _is_for(m, job):
    """Not what they put up themselves, and not what they have just failed at."""
    return job["by"] != m.who and _bad_tries(m, job) < TRIES - 1


def _bad_tries(m, job):
    """How often they handed in something for this job today that was no work."""
    rows = m.db.execute(
        "SELECT s.body FROM step s JOIN look l ON l.id=s.look WHERE l.who=? AND s.op='hand_in' AND s.state='no' AND"
        " s.t>?",
        (m.who, m.now.t - DAY),
    ).fetchall()
    return sum(f'"{job["id"]}"'.casefold() in row[0].casefold() for row in rows)


def _to_check(m):
    return _jobs(m, state="handed_in", by=m.who)


NAMES["open_job"] = lambda m: {job["id"]: job["id"] for job in _jobs(m, state="open")[::-1] if _is_for(m, job)}
NAMES["my_job"] = lambda m: {job["id"]: job["id"] for job in _jobs(m, state="taken", who=m.who)}
NAMES["checked_job"] = lambda m: {job["id"]: job["id"] for job in _to_check(m)}
KINDS.update(open_job="job on the board", my_job="job of yours", checked_job="job that was handed in to you")


def _find(m, job):
    return m.db.execute("SELECT * FROM job WHERE id=?", (job,)).fetchone()


def _offer_take(m):
    jobs = _open(m)
    if not jobs or _jobs(m, state="taken", who=m.who):
        return None
    poor = m.world.rent and purse(m) < 2 * m.world.rent.each_day
    new = jobs[0]["id"] == _just_seen(m)
    return Offer(
        f"take {jobs[0]['id']}, before somebody else does."
        if new and m.narrow
        else "take one of the jobs on the board, before somebody else does.",
        {"job": [job["id"] for job in jobs]},
        90 if new else 84 if poor else 70,
    )


def _take(m, job):
    if _jobs(m, state="taken", who=m.who):
        raise No("You have a job already. Hand it in first.")
    row = _find(m, job)
    _change(m, row, "taken", who=m.who, why=None)
    m.event("job", f"{m.me.name} took a job for {m.world.money.short(row['pay'])}: {row['what']}", m.who)
    if row["by"] in m.world.people:
        m.tell(row["by"], "job", f"{m.me.name} took your job {job}.", by=m.who)
    m.wake(m.who, "job", 20, job)
    return f"You took {job}. Do it, then hand it in."


def _offer_hand_in(m):
    """When nobody has just said something to them, this is a quiet look of its own. In between everything else a
    small AI only says that it's done, and a large one says things that have nothing to do with anything."""
    jobs = [job["id"] for job in _jobs(m, state="taken", who=m.who)]
    if not jobs:
        return None
    quiet = () if newest(m) or outside(m) else ("run", "read_note")
    return Offer(f"give in {' or '.join(jobs)}. Write out the whole finished work.", {"job": jobs}, 92, alone=quiet)


def _hand_in(m, job, work):
    row, money = _find(m, job), m.world.money
    work = without_title(work, row["what"])
    missing = what_is_missing(work, row["what"]) or (
        "You've handed in the very same thing before."
        if not _answer(m, row)  # where there is one right answer it may well be the same
        and any(
            same(work) == same(old["work"] or "")
            for old in m.db.execute("SELECT work FROM job WHERE who=? AND id<>?", (m.who, job))
        )
        else ""
    )
    if not missing and not all(same(word) in same(work) for word in _answer(m, row)):
        missing = "That's not right. Find out more, ask the others, then hand it in again."
    if missing and _bad_tries(m, row) >= TRIES - 1:
        return _let_go(m, row)
    if missing:
        raise No(missing)
    _change(m, row, "handed_in", work=work)
    if row["by"] == WORLD:
        _pay(m, _find(m, job))
        return f"You handed in {job} and got {money.words(row['pay'])}."
    m.event(
        "job",
        f"{m.me.name} handed in a"
        f" job{' to ' + m.name(row['by']) if row['by'] in m.world.people else ', and it waits for you'}: {row['what']}",
        m.who,
        to=row["by"] if row["by"] in m.world.people else None,
        said=work,
    )
    if row["by"] in m.world.people:
        m.tell(
            row["by"],
            "job",
            f"{m.me.name} handed in your job {job}. Look at it, then pay it or send it back.",
            by=m.who,
        )
        m.wake(row["by"], "job", 10, job)
    return f"You handed in {job}. The money comes when somebody has looked at it."


def _answer(m, row):
    """The words without which the work is wrong. Only jobs from the world's own list can have some."""
    return next((job.answer for job in m.world.jobs if row["by"] == WORLD and job.what == row["what"]), ())


def _let_go(m, row):
    _change(m, row, "open", who=None)
    m.event("job", f"{m.me.name} gave up on a job: {row['what']}", m.who)
    if row["by"] in m.world.people:
        m.tell(row["by"], "job", f"{m.me.name} gave up on your job {row['id']}. It's on the board again.", by=m.who)
    return f"That wasn't it either, so {row['id']} is on the board again, for somebody else."


# == Is this work? ==

ORDERS = "write make invent find list draw count describe think".split()  # who begins with it only tells what to do
NUMBERS = "two three four five six seven eight nine ten eleven twelve".split()
PIECES = "lines line reasons sentences verses rules excuses questions ideas ways tips wishes jokes".split()
SMALL_WORDS = (
    "a an the my your his her i ive have has had is are was were be been it its this that here now all just and for of"
    " to on in at with job work task form please pay me thanks thank you"
).split()
DONE = (
    "done finished finish complete completed ready written wrote write submitted submit sent handed hand made did"
    " filled created posted printed delivered"
).split()


JOB_ID = re.compile(r"j\d+")


def _words_of(text):
    return [word for word in (same(one) for one in re.split(r"[\s/–—-]+", text)) if word]


def without_title(work, title, everywhere=False):
    """Small AIs begin by saying the job once more. What counts is what comes after it."""
    wanted, letters = same(title), [(letter, n) for n, one in enumerate(work) for letter in same(one)]
    at = "".join(letter for letter, _ in letters).find(wanted) if wanted else -1
    if at < 0 or at and not everywhere:
        return work
    before, after = work[: letters[at][1]], work[letters[at + len(wanted) - 1][1] + 1 :].lstrip(" \n.:;,-–—\"'")
    return f"{before} {without_title(after, title, True)}" if everywhere else after


def what_is_missing(work, title):
    """Why this can't be the finished work, or "". It can't say whether the work is good, only whether there is any."""
    whole, work = work, without_title(work, title, everywhere=True)
    words, asked = _words_of(work), _words_of(title.split(":")[0])  # behind it often stands what belongs into the work
    if not words:
        return "That's only the name of the job. Write out what you made or found."
    if words[0] in ORDERS and words[:1] == asked[:1]:
        return "That says what there is to do. Do it, and hand in what came out of it."
    own = "".join(word for word in words if word not in (*SMALL_WORDS, *DONE, *asked) and not JOB_ID.fullmatch(word))
    says_done = work != whole or any(word in DONE for word in words)
    echo = not own and (len(words) < 5 or says_done or same(title).startswith("".join(words)))
    if echo or not any(letter.isdigit() for letter in own) and (len("".join(words)) < 8 or len(own) < 8 and says_done):
        return "That's not the finished work. Write out what you made or found, word for word."
    many, pieces = _pieces_asked(asked), [one for one in re.split(r"[\n.!?;|]+", work) if same(one)]
    if len(pieces) < many and len(words) < 3 * many:
        return f"That's too short. The job asks for {NUMBERS[many - 2]}, and there {_is(len(pieces))}."
    return ""


def _is(count):
    return f"are {count}" if count > 1 else "is one"


def _pieces_asked(asked):
    """ "four short and funny lines" -> 4."""
    for n, word in enumerate(asked):
        if word in NUMBERS and any(piece in PIECES for piece in asked[n + 1 : n + 6]):
            return NUMBERS.index(word) + 2
    return 0


def _pay(m, row, words=None):
    """The one place where a job is paid. m.who is whoever did the work."""
    m, money = m.of(row["who"]), m.world.money
    from_whom = f"held:{row['id']}" if row["by"] in m.world.people else "outside:jobs"
    record(
        m.db,
        m.now,
        f"job-{row['id']}",
        "job",
        {from_whom: -row["pay"], f"purse:{m.who}": row["pay"]},
        f"For a job: {row['what']}",
    )
    _change(m, row, "paid", back=m.now.t + row["again"] * DAY if row["again"] else None)
    m.event(
        "job",
        words or f"{m.me.name} did a job and got {money.short(row['pay'])}: {row['what']}",
        m.who,
        said=row["work"],
    )


def _offer_post(m):
    coins = purse(m)
    if coins < 10 or len(_jobs(m, state="open", by=m.who)) + len(_jobs(m, state="taken", by=m.who)) >= POSTED_AT_ONCE:
        return None
    rent = m.world.rent.each_day if m.world.rent else 0
    if coins <= rent:
        return None
    return Offer(
        "put up a small job for the others. The pay comes out of your purse now.",
        {"pay": (1, coins - rent, max(1, min(coins - rent, coins // 10)))},
        20,
    )


def _post(m, what, pay):
    if pay > purse(m):
        raise No(f"You have only {m.world.money.words(purse(m))}.")
    if len(_jobs(m, state="open", by=m.who)) + len(_jobs(m, state="taken", by=m.who)) >= POSTED_AT_ONCE:
        raise No("Two of your jobs are up already.")
    if any(same(job["what"]) == same(what) for job in _jobs(m, state="open")):
        raise No("That job is on the board already.")
    job = put_up(m, what, pay, m.who)
    record(
        m.db, m.now, f"hold-{job}", "job", {f"purse:{m.who}": -pay, f"held:{job}": pay}, f"Put aside for a job: {what}"
    )
    m.event("job", f"{m.me.name} put up a job for {m.world.money.short(pay)}: {what}", m.who)
    return f"Your job {job} is on the board, and {m.world.money.words(pay)} lie ready for it."


def _offer_pay(m):
    jobs = [job["id"] for job in _to_check(m)]
    return Offer(f"the work for {' or '.join(jobs)} is good, so pay it.", {"job": jobs}, 90) if jobs else None


def _pay_job(m, job):
    row = _find(m, job)
    _pay(m, row, f"{m.me.name} paid {m.name(row['who'])} {m.world.money.short(row['pay'])} for a job: {row['what']}")
    m.tell(
        row["who"],
        "job",
        f"{m.me.name} liked your work for {job} and paid you {m.world.money.words(row['pay'])}.",
        by=m.who,
    )
    m.wake(row["who"], "job", 5, job)
    return f"You paid {m.name(row['who'])} for {job}."


def _offer_send_back(m):
    jobs = [job["id"] for job in _to_check(m)]
    return Offer(f"the work for {' or '.join(jobs)} isn't good yet. Say why.", {"job": jobs}, 58) if jobs else None


def _send_back(m, job, why):
    row = _find(m, job)
    send_back(m, row, why)
    return f"You sent {job} back to {m.name(row['who'])}."


def send_back(m, row, why):
    """By a person, or by the watcher when m.who is None."""
    _change(m, row, "taken", why=why)
    name = m.me.name if m.who else "Whoever wants it"
    m.tell(row["who"], "job", f"{name} sent your work for {row['id']} back and says", said=why, by=m.who)
    m.wake(row["who"], "job", 5, row["id"])
    m.event(
        "job" if m.who else "you",
        f"{m.me.name if m.who else 'You'} sent a job back to {m.name(row['who'])}: {row['what']}",
        m.who,
        to=row["who"],
        said=why,
    )


def take_down(m, row, words=None):
    """Off the board. What a person had put aside for it goes back to them."""
    held = balance(m.db, f"held:{row['id']}")
    if held:
        record(
            m.db,
            m.now,
            f"back-{row['id']}",
            "job",
            {f"held:{row['id']}": -held, f"purse:{row['by']}": held},
            f"Back, because nobody did it: {row['what']}",
        )
    if row["who"] and row["state"] in ("taken", "handed_in"):
        m.tell(row["who"], "job", f"The job {row['id']} was taken down.")
    _change(m, row, "taken_down")
    if words:
        m.event("job", words)


def pay_by_watcher(m, row):
    name, money = m.name(row["who"]), m.world.money
    _pay(m, row, f"You paid {name} {money.short(row['pay'])} for a job: {row['what']}")
    m.tell(row["who"], "job", f"Your work for {row['id']} was accepted and you got {money.words(row['pay'])}.")
    m.wake(row["who"], "job", 3, row["id"])


# == What the clock does with the board ==


def _look_after(m, late):
    """Once an hour of the day would be too much; once a day is enough: old jobs go, and those that come again come
    again."""
    for row in m.db.execute("SELECT * FROM job WHERE state IN ('open','taken','handed_in','paid')").fetchall():
        old = m.now.t - row["changed"] >= DAY
        if row["state"] == "handed_in" and old:
            _pay(m, row)
            m.tell(
                row["who"],
                "job",
                f"Nobody had anything to say about your work for {row['id']}, so it was paid: "
                f"{m.world.money.words(row['pay'])}.",
            )
        elif row["state"] == "taken" and old:
            m.tell(row["who"], "job", f"You had {row['id']} for a whole day, so it is back on the board.")
            _change(m, row, "open", who=None)
        elif row["state"] == "open" and old and row["by"] in m.world.people:
            m.tell(
                row["by"],
                "job",
                f"Nobody took your job {row['id']}. You have the {m.world.money.words(row['pay'])} back.",
            )
            take_down(m, row, f"Nobody took {m.name(row['by'])}'s job: {row['what']}")
        elif row["state"] == "paid" and row["back"] and row["back"] <= m.now.t:
            m.db.execute("UPDATE job SET back=NULL WHERE id=?", (row["id"],))
            put_up(m, row["what"], row["pay"], WORLD, row["again"])
            m.event("job", f"There is a job on the board again for {m.world.money.short(row['pay'])}: {row['what']}")


@part("board", order=26, rank=56, title="Jobs on the board", needs="take_job")
def _board(m):
    for n, job in enumerate(_open(m)):
        by = f" {m.name(job['by'])} asks for it and pays." if job["by"] in m.world.people else ""
        yield 62 - n, f"{job['id']}, pays {m.world.money.words(job['pay'])}: {job['what']}{by}"


@part("my_jobs", order=62, rank=91, title="", quiet=True)
def _my_jobs(m):
    for job in _jobs(m, state="taken", who=m.who):
        yield f"You took {job['id']}, {m.world.money.words(job['pay'])}, not handed in yet: {quoted(job['what'])}"
        if job["why"]:
            yield f"Your last work for {job['id']} came back: {quoted(job['why'])}"
    for job in _to_check(m)[:2]:
        yield (
            f"{m.name(job['who'])} handed in {job['id']}, for which you pay {m.world.money.words(job['pay'])}:"
            f" {quoted(job['what'])}"
        )
        for line in barred(job["work"], 6, 400):
            yield 88, line


JOB = {"open_job": Field("open_job"), "my_job": Field("my_job"), "checked_job": Field("checked_job")}
add(
    Activity(
        "work",
        lambda world, row: -world.people[row["id"]].work.tires_hour,
        _pay_work,
        lambda m, row, detail: f"{busy_with(m.me.work.what)} until {m.clock(row['until'])}",
        "busy",
    ),
    Step("work", {"minutes": Field("number", 1440)}, _offer_work, _work, closes=True),
    Step("take_job", {"job": JOB["open_job"]}, _offer_take, _take),
    Step("hand_in", {"job": JOB["my_job"], "work": Field("words", 600)}, _offer_hand_in, _hand_in),
    Step("post_job", {"what": Field("words", 120), "pay": Field("number", 1_000_000_000)}, _offer_post, _post),
    Step("pay_job", {"job": JOB["checked_job"]}, _offer_pay, _pay_job),
    Step("send_back", {"job": JOB["checked_job"], "why": Field("words", 160)}, _offer_send_back, _send_back),
    Wake("work_done", "Your work is over for now."),
    Wake("job"),
    Daily("board", lambda world: world.morning, _look_after),
)
