"""Their own files and their own computer. Only for people whose `can` in person.yaml has notes or computer.

Both are in the rooms, which are slow and another program, so these steps are done outside of the ledger, and only
what came of them is written into it.
"""

import json
import re

from .reads import barred, part
from .steps import Field, No, Offer, Step, add, cut, listed

NAME = re.compile(r"[^\w .-]+")
NOTE_LETTERS, SECONDS = 2_000, 20


def file_name(said):
    """ "Price list" -> "Price list.txt". Never a way to another folder."""
    name = NAME.sub("", said.replace("\\", "/").rpartition("/")[2]).strip(" .")[:40].strip(" .")
    if not name:
        raise No("The note needs a name of letters.")
    return name if re.search(r"\.\w{1,5}$", name) else f"{name}.txt"


def _can(m, what):
    return m.rooms and what in m.me.can


def _offer_write(m):
    return (
        Offer("keep something in a file of your own. It replaces an older one of that name.", {}, 26)
        if _can(m, "notes")
        else None
    )


def _write(out, name, text):
    out.rooms.write(out.who, file_name(name), text)
    return file_name(name)


def _wrote(m, name, text, result):
    m.event("note", f"{m.me.name} wrote a note, {result}.", m.who, said=text)
    return f"You wrote the note {result}."


def _offer_read(m):
    names = _written(m) if _can(m, "notes") else []
    return Offer(f"read {listed(names, 'or')} again.", {"name": names}, 16) if names else None


def _written(m):
    """The names of their notes, the newest first."""
    rows = m.db.execute(
        "SELECT s.body FROM step s JOIN look l ON l.id=s.look WHERE l.who=? AND s.op='write_note' AND s.state='ok' "
        "ORDER BY s.t DESC LIMIT 30",
        (m.who,),
    ).fetchall()
    return list(
        dict.fromkeys(file_name(str(json.loads(row[0]).get("name")) if row[0][-1:] == "}" else "note") for row in rows)
    )[:6]


def _read(out, name):
    wanted = file_name(name)
    there = [one["name"] for one in out.rooms.files(out.who)]
    found = (
        wanted
        if wanted in there
        else next((one for one in there if one.casefold().startswith(wanted.rpartition(".")[0].casefold())), None)
    )
    if not found:
        raise No(
            f"You have no file {wanted}. "
            + (f"There is: {', '.join(there[:8])}." if there else "You have none at all.")
        )
    return found, out.rooms.read(out.who, found)


def _did_read(m, name, result):
    found, text = result
    m.shows = text[:NOTE_LETTERS]
    return f"You read your note {found}."


def _offer_run(m):
    return (
        Offer("run a command in the Linux shell of your own computer. It has no internet.", {}, 28)
        if _can(m, "computer")
        else None
    )


def _run(out, command):
    return out.rooms.run(out.who, command, SECONDS, ahead=out.ahead, zone=out.zone)


def _ran(m, command, result):
    out = result.out.strip()
    m.shows = (out or "It printed nothing.")[:NOTE_LETTERS]
    m.event("computer", f"{m.me.name} did something on the computer.", m.who, said=cut(command, 200))
    return "You ran your command." if not result.code else f"Your command ended with an error, number {result.code}."


@part("files", order=14, rank=30)
def _files(m):
    if not _can(m, "notes"):
        return
    names = _written(m)
    if names:
        yield f"Your notes: {listed(names)}."


@part("shown", order=56, rank=70, quiet=True)
def _shown(m):
    """What came out of the last look: a note they opened, the output of a command."""
    rows = m.db.execute(
        "SELECT s.said,s.shows FROM step s JOIN look l ON l.id=s.look WHERE l.who=? AND l.state='done' AND s.shows<>'' "
        "AND l.n>=(SELECT max(n) FROM look WHERE who=? AND state='done') ORDER BY s.n",
        (m.who, m.who),
    ).fetchall()
    for row in rows:
        yield row["said"].rstrip(".") + ". This stands there:"
        yield from barred(row["shows"], 14, 700)


add(
    Step(
        "write_note",
        {"name": Field("words", 40), "text": Field("words", NOTE_LETTERS)},
        _offer_write,
        _wrote,
        outside=_write,
    ),
    Step("read_note", {"name": Field("words", 40)}, _offer_read, _did_read, outside=_read),
    Step("run", {"command": Field("words", 500)}, _offer_run, _ran, outside=_run, twice=False),
)
