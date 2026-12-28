"""The ledger: one SQLite file for one world.

with store.write() as db:           one writer at a time, all of it or nothing. Nothing slow belongs in here
    record(db, when, "rent-raju-2026-05-04", "rent", {"purse:raju": -60, "outside:rent": 60}, "Rent for the night.")
with store.read() as db:            one moment of the ledger. Never waits for a writer
tables("kitty", "CREATE TABLE kitty_share(...) STRICT")              what a module remembers, said when it's imported
"""

from contextlib import contextmanager
import errno
import json
from pathlib import Path
import re
import shutil
import sqlite3
import threading
import time

SCHEMA = Path(__file__).with_name("schema.sql")
VERSION = 1  # and it stays 1, and schema.sql as it is. What is new goes into GROWN, so an older program still opens it
GROWN = {"worlds": []}  # name -> [sql], what came after schema.sql and what modules add. See tables()
ROOM = 5_000_000  # bytes on the disk, or it still counts as full
NO_ROOM = (
    "The disk is full, so everything stands still here. Make some room on this computer, and it goes on by itself."
)


class WrongLedger(Exception):
    """The file is there, but it isn't a ledger this version can read."""


def no_room(error):
    """Did this go wrong because the disk is full? For its -shm file SQLite only speaks of an I/O error."""
    error = error.__cause__ or error
    full = (sqlite3.SQLITE_FULL, sqlite3.SQLITE_IOERR_SHMSIZE)
    return getattr(error, "sqlite_errorcode", 0) in full or getattr(error, "errno", 0) == errno.ENOSPC


def tables(name, *sql):
    """The tables of a module, each with `name_` in front. Every text runs once in every ledger, in this order, whole or
    not at all. One that has run anywhere is never changed again: what is new is one more text behind it. They only add,
    so that yesterday's version still gets along with the ledger."""
    if name in GROWN:
        raise ValueError(f"there are tables of {name} already")
    GROWN[name] = list(sql)


def _statements(sql):
    """One after the other. sqlite3 runs a whole text at once only by ending the write it belongs to."""
    one = ""
    for piece in re.split("(?<=;)", sql):
        one += piece
        if sqlite3.complete_statement(one):
            yield one
            one = ""
    yield one  # the last one needs no semicolon, and nothing or a comment does no harm


class Store:
    def __init__(self, path, safe=True):
        """safe=False doesn't wait for the disk. Only for rehearsals, where nothing is lost with the file."""
        self.path, self.safe = str(path), safe
        self.lock = threading.RLock()
        self.writes = 0  # goes up with every write, so that a picture isn't painted for nothing
        self.full = False  # the last write found no room on the disk
        self._readers, self._readers_lock, self._local = [], threading.Lock(), threading.local()
        self._writer = self._open()
        try:
            self._wal()
            self._writer.execute(f"PRAGMA synchronous={'FULL' if safe else 'OFF'}")
            self._prepare()
        except sqlite3.DatabaseError as wrong:
            self._writer.close()
            raise WrongLedger(f"{self.path} can't be read as a world: {wrong}.") from wrong
        except WrongLedger:
            self._writer.close()
            raise

    def _open(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None, check_same_thread=False)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def _wal(self):
        """SQLite doesn't wait by itself here when another program is just making the same ledger."""
        until = time.monotonic() + 10
        while True:
            try:
                return self._writer.execute("PRAGMA journal_mode=WAL")
            except sqlite3.OperationalError as error:
                if error.sqlite_errorcode != sqlite3.SQLITE_BUSY or time.monotonic() > until:
                    raise
            time.sleep(0.01)

    def _prepare(self):
        with self.write() as db:
            found = db.execute("PRAGMA user_version").fetchone()[0]
            if found != VERSION:
                if found or db.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone():
                    raise WrongLedger(f"{self.path} was written by another version of the program.")
                for statement in _statements(SCHEMA.read_text()):
                    db.execute(statement)
                db.execute(f"PRAGMA user_version={VERSION}")
        self._grow()

    def _grow(self):
        """What this ledger doesn't have yet, all of it or nothing. Another program that opens it now waits meanwhile."""
        with self.write() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS grown(name TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY(name,n)) STRICT,"
                " WITHOUT ROWID"
            )
            for name, texts in GROWN.items():
                had = db.execute("SELECT count(*) FROM grown WHERE name=?", (name,)).fetchone()[0]
                for n, sql in enumerate(texts[had:], had):
                    for statement in _statements(sql):
                        db.execute(statement)
                    db.execute("INSERT INTO grown(name,n) VALUES(?,?)", (name, n))

    @contextmanager
    def write(self):
        with self.lock:
            if self._writer.in_transaction:
                raise RuntimeError("a write inside a write")
            self._writer.execute("BEGIN IMMEDIATE")
            try:
                yield self._writer
                self._commit()
            except BaseException as error:
                self.full = self.full or no_room(error)
                if self._writer.in_transaction:
                    self._writer.execute("ROLLBACK")
                raise

    def _commit(self):
        self._writer.execute("COMMIT")
        self.writes += 1
        if self.full:  # a small write may still find a place when nothing else does
            self.full = shutil.disk_usage(Path(self.path).parent).free < ROOM

    @contextmanager
    def read(self):
        db, reading = self._reader()
        with reading:
            if db.in_transaction:  # a read inside a read sees the same moment
                yield db
                return
            db.execute("BEGIN")
            try:
                yield db
            finally:
                db.execute("ROLLBACK")

    def _reader(self):
        """Every thread keeps a connection of its own, so that nobody waits for anybody. Only close() does, by the lock
        beside it."""
        mine = getattr(self._local, "mine", None)
        if mine is None:
            mine = self._local.mine = self._open(), threading.RLock()
            mine[0].execute("PRAGMA query_only=ON")
            with self._readers_lock:
                self._readers.append(mine)
        return mine

    def close(self):
        """Waits for whoever is reading. A connection that is closed in the middle of a question takes the whole
        program with it."""
        with self._readers_lock:
            readers, self._readers = self._readers, []
        for db, reading in readers:
            with reading:
                db.close()
        with self.lock:
            self._writer.close()

    def backup(self, path):
        """A whole copy in one file, also while people live in here."""
        copy = sqlite3.connect(str(path))
        try:
            with self.read() as db:
                db.execute("SELECT 1 FROM meta").fetchone()
                db.backup(copy)
            copy.execute("PRAGMA journal_mode=DELETE")
        finally:
            copy.close()


# == Small things kept by name ==


def get(db, key, otherwise=None):
    row = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return json.loads(row[0]) if row else otherwise


def put(db, key, value):
    db.execute(
        "INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT DO UPDATE SET value=excluded.value",
        (key, json.dumps(value, ensure_ascii=False)),
    )


# == Money ==
# purse:raju      what somebody has
# held:J3         the pay of a job that lies ready until the work is done
# outside:rent    where money comes from and goes to. Only these may be below zero


def record(db, when, key, what, lines, words):
    """Moves money once. Gives False, and does nothing, when this key has been booked before.

    words is one sentence for every account, or a dict with a sentence for each."""
    lines = {account: coins for account, coins in lines.items() if coins}
    if any(type(coins) is not int for coins in lines.values()) or sum(lines.values()):
        raise ValueError(f"{what}: the lines don't add up")
    if any(
        account.partition(":")[0] not in ("purse", "held", "outside") or not account.partition(":")[2]
        for account in lines
    ):
        raise ValueError(f"{what}: no such account")
    if db.execute("SELECT 1 FROM entry WHERE key=?", (key,)).fetchone():
        return False
    entry = db.execute(
        "INSERT INTO entry(key,what,at,t,clock,day) VALUES(?,?,?,?,?,?)",
        (key, what, when.at, when.t, when.clock, when.day),
    ).lastrowid
    for account, coins in lines.items():
        after = balance(db, account) + coins
        db.execute(
            "INSERT INTO balance(account,coins) VALUES(?,?) ON CONFLICT DO UPDATE SET coins=excluded.coins",
            (account, after),
        )
        db.execute(
            "INSERT INTO line(entry,account,coins,after,words) VALUES(?,?,?,?,?)",
            (entry, account, coins, after, words if isinstance(words, str) else words.get(account, what)),
        )
    return True


def balance(db, account):
    row = db.execute("SELECT coins FROM balance WHERE account=?", (account,)).fetchone()
    return row[0] if row else 0


def audit(db):
    """Adds everything up again. An empty list is what we want."""
    faults = [
        f"booking {row[0]} is {row[1]} off"
        for row in db.execute("SELECT entry,sum(coins) FROM line GROUP BY entry HAVING sum(coins)<>0")
    ]
    faults += [
        f"{row[0]} is {row[1]} off"
        for row in db.execute(
            "SELECT account,sum(coins) FROM (SELECT account,coins FROM balance UNION ALL SELECT account,-coins FROM"
            " line) GROUP BY account HAVING sum(coins)<>0"
        )
    ]
    faults += [
        f"{row[0]} is below zero"
        for row in db.execute("SELECT account FROM balance WHERE coins<0 AND account NOT LIKE 'outside:%'")
    ]
    return faults
