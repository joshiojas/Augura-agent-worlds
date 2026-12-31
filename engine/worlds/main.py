"""Puts the parts together and looks after them. build() is the only place that names the real ones."""
from collections.abc import Callable
import fcntl
import logging
import os
from pathlib import Path
import re
import shutil
import signal
import sqlite3
import threading
import time
import traceback
from zoneinfo import ZoneInfo

from . import VERSION, asks, clean, copies, log, picture, where, world
from .life import Life, begin, living
from .maker import Maker
from .settings import HERE, Settings, folder_of, in_container
from .setup import Setup
from .store import NO_ROOM, Store, WrongLedger, no_room
from .web import Door, Refused, Site, host_port

NEEDED_BYTES = 300_000_000
CARE_SECONDS = 600
STOP_SECONDS = 8                                        # Docker waits ten before it pulls the plug


def milliseconds() -> int:
    return time.time_ns() // 1_000_000


class App:
    """The running program. The page asks it, and it knows which world is alive."""

    def __init__(
        self,
        folder: Path,
        worlds: Path,
        settings: Settings,
        mind,
        rooms,
        *,
        now: Callable[[], int] = milliseconds,
        setup: Setup | None = None,
    ):
        self.folder, self.worlds, self.settings, self.mind, self.rooms, self.now = (
            Path(folder),
            Path(worlds),
            settings,
            mind,
            rooms,
            now,
        )
        self.ledger = self.folder / "ledger.db"
        self.setup = setup or Setup(
            settings, mind, cards=self.cards, watched=self.watched, changed=self.nudge, life=lambda: self.life
        )
        self.maker = Maker(
            self.folder,
            mind,
            missing=self.setup.missing,
            patience=self.setup.worth_waiting,
            taken=lambda id: (self.worlds / id).exists(),
            changed=self.nudge,
            kept=self._other_cards,
        )
        self.store: Store | None = None
        self.life: Life | None = None
        self.site: Site | None = None
        self.trouble: str | None = None
        self.last_picture: dict | None = None
        self.changing = threading.Lock()                # held while a world begins or ends
        self.over, self.awake = threading.Event(), threading.Event()
        self.awake.set()
        self._cards: tuple[float, list[dict]] = (-1e9, [])
        settings.changed(self._tell_life)

    # == what the page asks for ==

    def state(self) -> dict:
        self.awake.wait(8)                              # after a restart, or the page would show the setup for a moment
        life, trouble, shown = self.life, self.trouble, None
        if life:
            try:
                shown = self.last_picture = picture.picture(life)
            except Exception as error:
                log(f"The picture of the world couldn't be drawn: {where(error)}")
                shown, trouble = (
                    self.last_picture,
                    "Something broke while drawing this page, so it may be a little old. The people live on.",
                )
            trouble = NO_ROOM if life.store.full else trouble
        state = {
            "version": VERSION,
            "stage": "living" if life else "setup",
            "setup": self.setup.state() | {"making": self.maker.state()},
            "picture": shown,
        }
        return state | ({"trouble": trouble} if trouble else {})

    def person(self, who: str) -> dict:
        life = self._life()
        return picture.person(life, who) or self._nobody()

    def file(self, who: str, name: str) -> dict:
        life = self._life()
        if not picture.person(life, who):
            self._nobody()
        if not name or len(name) > 300:
            raise Refused(400, "This needs the name of a file")
        try:
            return {"name": name, "text": self.rooms.read(who, name)}
        except Exception as error:
            words = getattr(error, "words", None)
            if not words:
                raise
            raise Refused(404, words) from None

    def chat(self, id: str, before: int | None) -> list[dict]:
        return picture.older(self._life(), id, before)

    def do(self, body: dict) -> dict:
        try:
            words = asks.do(self, body)
            return {"ok": True} | ({"words": words} if words else {})
        except asks.No as no:
            return {"ok": False, "words": str(no)}

    def _life(self) -> Life:
        if not self.life:
            raise Refused(404, "Nobody lives here yet")
        return self.life

    @staticmethod
    def _nobody():
        raise Refused(404, "Nobody by that name lives here")

    def cards(self) -> list[dict]:
        """The worlds one can start. Read again after a while, for those who write one."""
        when, cards = self._cards
        if time.monotonic() - when > 5:
            cards = world.cards(self.worlds) + self.maker.cards()
            self._cards = time.monotonic(), cards
        return cards

    def _other_cards(self) -> None:
        """Somebody has made a world or deleted one, so the list is read again."""
        self._cards = (-1e9, [])
        self.nudge()

    def watched(self) -> bool:
        return bool(self.site and self.site.feed.streams)

    def nudge(self) -> None:
        if self.site:
            self.site.feed.nudge()

    def _tell_life(self) -> None:
        """Another AI or another limit: whoever waits for the old one need not wait any longer."""
        if self.life:
            self.life.try_again()

    # == a world begins ==

    def begin(self, name: str, clock: str, zone: str) -> str:
        if not self.changing.acquire(blocking=False):
            raise asks.No("A world is just being started or cleared away. One moment.")
        try:
            if self.life:
                raise asks.No("Somebody lives here already. To begin another world, start over first.")
            card = next((card for card in self.cards() if card["id"] == name), None)
            if not card:
                raise asks.No("There is no such world.")
            missing = (
                [f"{card['title']} has mistakes in it: {' '.join(card['problems'][:5])}"] if card["problems"] else []
            )
            missing += [words] if (words := self.setup.missing()) else []
            if shutil.disk_usage(self.folder).free < NEEDED_BYTES:
                missing.append(
                    "The disk of this computer is nearly full. A world needs about 300 MB, make some room first."
                )
            if missing:
                raise asks.No(" ".join(missing))
            if self.ledger.exists():                    # one that couldn't be opened
                self._put_aside()
            wish = {"do": "start", "world": name, "clock": clock, "zone": known_zone(zone)}
            self.settings.put(unfinished=wish)          # from here on a restart finishes it
            try:
                self._begin(wish)
            except Exception as error:
                log(f"{name} couldn't be started: {where(error)}")
                self.settings.put(unfinished=None)
                self._forget_ledger()
                self.maker.wake()
                raise asks.No(
                    f"{card['title']} couldn't be started. The log of the world says where it broke."
                ) from error
            self.trouble = None
            return f"{card['title']} opens."
        finally:
            self.changing.release()

    def _begin(self, wish: dict) -> None:
        """Can be done again from any point where it was broken off."""
        store = Store(self.ledger)
        if not living(store):
            found, problems = world.read(self.maker.folder_of(wish["world"]) or self.worlds / wish["world"])
            if not found or problems:
                store.close()
                raise ValueError("the world has mistakes in it")
            for one in self._rooms() or ():  # left over from a world that ended while the rooms didn't answer
                self.rooms.close_room(one)
            begin(store, found, now=self.now(), clock=wish["clock"], zone=wish["zone"])
        self._live(store)
        self.settings.put(unfinished=None)
        log(f"{wish['world']} is alive")

    def _live(self, store: Store) -> None:
        self.maker.rest()  # the people need the AI now
        self.mind.rest(False)
        life, zone = Life(store, None, self.mind, self.rooms, self.now, self.settings), living(store)["zone"]
        self.mind.zone = lambda: zone
        self.mind.people(list(life.world.people))
        life.start()
        self.store, self.life = store, life
        self.nudge()

    # == a world ends ==

    def start_over(self) -> str:
        if not self.changing.acquire(blocking=False):
            raise asks.No("A world is just being started or cleared away. One moment.")
        try:
            if not self.life and not self.ledger.exists():
                raise asks.No("Nobody lives here yet.")
            self.settings.put(unfinished={"do": "start_over", "copy": self._new_name()})
            return self._start_over(self.settings.get("unfinished"))
        finally:
            self.changing.release()

    def _start_over(self, wish: dict) -> str:
        """Copy first, delete after. Can be done again from any point where it was broken off."""
        life, self.life, self.last_picture = self.life, None, None
        if life:
            life.stop()
        target, who = self.folder / "old" / wish["copy"], self._rooms()
        lost = (
            " The rooms didn't answer, so what people wrote there isn't in the copy."
            if who is None and self.rooms
            else ""
        )
        if self.ledger.exists() and not target.exists():
            try:
                store = self.store or Store(self.ledger)
                self.store = store
                target.parent.mkdir(mode=0o700, exist_ok=True)
                copies.make(target, store, self.rooms, who or ())
            except Exception as error:
                log(f"The old world couldn't be copied: {where(error)}")
                self.settings.put(unfinished=None)
                self._open_again()
                raise asks.No(
                    "The old world couldn't be copied, so nothing was deleted. Is the disk full? "
                    "If the rooms are the trouble, "
                    "start the world again from the terminal and try once more."
                ) from None
        for one in who or ():
            try:
                self.rooms.close_room(one)
            except Exception as error:
                log(f"The room of {one} couldn't be cleared: {where(error)}")
        self.mind.people([])
        self._forget_ledger()
        self.settings.put(unfinished=None)
        self.trouble = None
        self.mind.rest(False)                           # it was, if the world was stopped at the end
        self.maker.wake()
        self.nudge()
        log(f"Everybody has left. A copy of them is kept in old/{wish['copy']}")
        return f"Everybody has left. This world is kept in Docker as old/{wish['copy']}.{lost} You can begin again."

    def _rooms(self) -> list[str] | None:
        """Who has a room. None when the rooms don't answer."""
        try:
            return list(self.rooms.everybody())
        except Exception as error:
            log(f"The rooms don't answer: {where(error)}")
            return None

    def _new_name(self, end: str = "") -> str:
        """The date and the time, and never a name that is taken."""
        name, number = time.strftime("%Y-%m-%d-%H%M%S"), 1
        while (self.folder / "old" / f"{name}{f'-{number}' if number > 1 else ''}{end}").exists():
            number += 1
        return f"{name}{f'-{number}' if number > 1 else ''}{end}"

    def _put_aside(self) -> Path:
        """A ledger that can't be opened is never deleted either."""
        self.store = None
        target = self.folder / "old" / self._new_name("-unopened")
        target.mkdir(mode=0o700, parents=True, exist_ok=True)
        for end in ("-wal", "-shm", ""):
            if (part := Path(f"{self.ledger}{end}")).exists():
                part.rename(target / f"ledger.db{end}")
        log(f"The ledger that couldn't be opened is kept in old/{target.name}")
        return target

    def _forget_ledger(self) -> None:
        if self.store:
            self.store.close()
        self.store = None
        for end in ("", "-wal", "-shm"):
            Path(f"{self.ledger}{end}").unlink(missing_ok=True)

    # == the program begins and ends ==

    def open(self) -> None:
        """Everything as it was before the restart, also what was only half done."""
        self.mind.changed = self.nudge
        try:
            self.mind.start()
        except Exception as error:
            log(f"The part that thinks couldn't begin: {where(error)}")
            self.trouble = "The part that thinks couldn't begin, so nobody can think. The log says why. " \
                           "Start the program once more from the terminal, nothing is lost."
        self.setup.start()
        self._go_on()
        self.maker.start(resting=self.life is not None)
        self.awake.set()
        threading.Thread(target=self._care, name="caretaker", daemon=True).start()

    def _go_on(self) -> None:
        wish = self.settings.get("unfinished")
        try:
            if wish and wish["do"] == "start_over":
                self._start_over(wish)
            elif wish:
                self._begin(wish)
            elif self.ledger.exists():
                self._open_again()
            if self.trouble == NO_ROOM:
                self.trouble = None
        except Exception as error:
            self.life = None
            if no_room(error) and self.trouble == NO_ROOM:
                return
            log(f"The world couldn't be opened: {error if isinstance(error, WrongLedger) else where(error)}")
            if no_room(error):
                self.trouble = NO_ROOM
            elif not self._back_to_a_copy(error):
                self.trouble = "The world that was here couldn't be opened, and the log says why. Nothing is lost. " \
                               "Start the program once more from the terminal, perhaps with an update. " \
                               "Or begin a new world here, then the old one is put aside."

    def _back_to_a_copy(self, error: Exception) -> bool:
        """When the ledger is broken, by a full disk or a lost power supply, the newest daily copy takes its place."""
        if not isinstance(error, (WrongLedger, sqlite3.DatabaseError)) or not broken(self.ledger):
            return False
        for copy in sorted((self.folder / "copies").glob("20*/ledger.db"), reverse=True):
            if broken(copy):
                continue
            try:
                self._put_aside()
                shutil.copyfile(copy, self.ledger)
                self._open_again()
                self.trouble = f"The ledger was broken, so the world goes on from the copy of {copy.parent.name}. " \
                               "The broken one is kept."
                return self.life is not None
            except Exception as again:
                log(f"The copy of {copy.parent.name} can't be opened either: {where(again)}")
        return False

    def _open_again(self) -> None:
        store = self.store or Store(self.ledger)
        found = living(store)
        if found:
            self._live(store)
            log(f"{found['world']} goes on")
        else:
            self.store = store
            self._forget_ledger()

    def _care(self) -> None:
        """A copy of the world each day. And one that found the disk full is opened as soon as there is room."""
        while not self.over.wait(CARE_SECONDS if self.store else 20):
            if self.trouble == NO_ROOM and self.changing.acquire(blocking=False):
                try:
                    self._go_on()
                    self.nudge()
                finally:
                    self.changing.release()
            store, life = self.store, self.life
            if store and life and self.changing.acquire(blocking=False):
                try:
                    copies.daily(self.folder / "copies", store, self.rooms, self._rooms() or ())
                except Exception as error:
                    log(f"Today's copy of the world didn't work: {where(error)}")
                finally:
                    self.changing.release()

    def stop(self) -> None:
        """Ends one part after the other. One that can't end properly doesn't keep the next from it."""
        self.over.set()
        site, self.site, life, self.life, store, self.store = self.site, None, self.life, None, self.store, None
        for part in (self.maker.stop, self.setup.stop, site and site.stop, life and life.stop, self.mind.stop, store and store.close):
            try:
                if part:
                    part()
            except Exception as error:
                log(f"Something didn't end properly: {where(error)}")


def broken(ledger: Path) -> bool:
    """Is this file damaged? One of another version isn't."""
    try:
        db = sqlite3.connect(f"file:{ledger}?mode=ro", uri=True)
        try:
            return db.execute("PRAGMA quick_check(1)").fetchone()[0] != "ok"
        finally:
            db.close()
    except sqlite3.DatabaseError:
        return True


OLD_NAMES = {"Asia/Calcutta": "Asia/Kolkata", "Asia/Katmandu": "Asia/Kathmandu", "Asia/Saigon": "Asia/Ho_Chi_Minh",
             "Asia/Rangoon": "Asia/Yangon", "Europe/Kiev": "Europe/Kyiv",
             "America/Buenos_Aires": "America/Argentina/Buenos_Aires"}


def known_zone(name: str) -> str:
    """The time zone of the browser, if this computer knows it. Chrome uses names that a new Linux has forgotten."""
    name = OLD_NAMES.get(name, name) if isinstance(name, str) else ""
    try:
        if re.fullmatch(r"[A-Za-z0-9_+/-]{1,60}", name):
            ZoneInfo(name)
            return name
    except (OSError, ValueError, KeyError):
        pass
    log("The time zone of the browser isn't known here, so the clock of the world runs in UTC")
    return "UTC"


# == the program ==

def _first(*places: Path) -> Path:
    return next((place for place in places if place.exists()), places[-1])


def build(env=os.environ) -> App:
    """The whole program, not started yet."""
    folder = folder_of(env)
    settings = Settings(folder, env.get("AW_OLLAMA") or "http://127.0.0.1:11434")
    worlds = Path(env.get("AW_WORLDS") or _first(Path("/app/worlds"), HERE / "worlds"))
    if env.get("AW_PRETEND"):                           # for people who work on the page, see dev.py
        from .dev import DiceMind, FolderRooms
        app = App(folder, worlds, settings, DiceMind(), FolderRooms(folder / "rooms"))
    else:
        from .mind import Mind
        from .rooms import Rooms
        claw = Path(env.get("AW_CLAW") or ("/claw" if in_container() else folder / "claw"))
        claw.mkdir(mode=0o700, parents=True, exist_ok=True)
        mind = Mind(settings, claw=claw, keep=folder, meter_port=int(env.get("AW_METER_PORT") or 8718))
        app = App(folder, worlds, settings, mind, Rooms(env.get("AW_ROOMS") or "/wire/rooms.sock"))
    port = host_port()
    host = env.get("AW_LISTEN") or ("0.0.0.0" if in_container() else "127.0.0.1")
    page = Path(env.get("AW_PAGE") or _first(Path("/app/page"), HERE / "page" / "dist"))
    app.site = Site(app, Door(folder), page, port=port, listen=(host, 8717 if in_container() else port))
    return app


class Plain(logging.Handler):
    """What the parts say through `logging`, as one plain line. With AW_DEBUG=1 the whole trace as well."""
    def emit(self, record: logging.LogRecord) -> None:
        error = record.exc_info[1] if isinstance(record.exc_info, tuple) else None
        log(record.getMessage() + (f": {where(error)}" if error else ""))
        if error and os.environ.get("AW_DEBUG"):
            print(clean("".join(traceback.format_exception(error))), flush=True)


def run(env=os.environ) -> int:
    os.umask(0o077)
    logging.basicConfig(level=logging.WARNING, handlers=[Plain()])
    logging.getLogger("worlds").setLevel(logging.INFO)
    folder = folder_of(env)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    if HERE in folder.parents:                          # there are keys in it, and this may be somebody's clone
        (folder / ".gitignore").write_text("*\n")
    alone = open(folder / "lock", "w")
    try:
        fcntl.flock(alone, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log("Another engine already looks after this world, so this one ends")
        return 1
    app, ending = build(env), threading.Event()

    def stopped(hook) -> None:
        """A thread that died. The page says so, the rest goes on."""
        if hook.exc_type is not SystemExit and hook.exc_value:
            log(f"{hook.thread.name if hook.thread else 'Something'} stopped: {where(hook.exc_value)}")
            app.trouble = (
                "A part of the engine stopped working. Start the world again from the terminal, nothing is lost."
            )
            app.nudge()
    threading.excepthook = stopped
    for one in (signal.SIGTERM, signal.SIGINT):
        signal.signal(one, lambda *_: ending.set())
    app.awake.clear()
    app.site.start()                                    # first the page: whatever breaks after this can be read there
    log(f"Augura Agent Worlds {VERSION}. The page is at http://127.0.0.1:{app.site.port}")
    app.open()
    ending.wait()
    log("Everybody falls asleep")
    last = threading.Thread(target=app.stop, name="stop", daemon=True)
    last.start()
    last.join(STOP_SECONDS)
    if last.is_alive():                                 # every step is one transaction, so nothing is half done
        log("Somebody is still in the middle of a thought. They get another one tomorrow")
    return 0
