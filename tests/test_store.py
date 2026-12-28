"""The ledger: nothing half done, nothing twice, and it always adds up."""

from pathlib import Path
import sqlite3
import threading
import unittest

from engine_help import Room
from worlds import steps, store

NOW = steps.when(1000, 1000, steps.zone_of("UTC"), "1970-01-01")


class Ledger(Room):
    def setUp(self):
        super().setUp()
        self.store = store.Store(self.folder / "a.db")
        self.addCleanup(self.store.close)

    def book(self, key, lines, words="x"):
        with self.store.write() as db:
            return store.record(db, NOW, key, "test", lines, words)

    def test_a_booking_adds_up_and_is_done_once(self):
        self.assertTrue(self.book("a", {"purse:ida": 50, "outside:gifts": -50}))
        self.assertFalse(self.book("a", {"purse:ida": 50, "outside:gifts": -50}))
        for lines in (
            {"purse:ida": 5},
            {"purse:ida": 1.5, "outside:gifts": -1.5},
            {"purse:ida": True, "outside:gifts": -1},
            {"somewhere": 5, "outside:gifts": -5},
            {"purse:": 5, "outside:gifts": -5},
        ):
            with self.assertRaises(ValueError):
                self.book("b", lines)
        with self.store.read() as db:
            self.assertEqual(
                (store.balance(db, "purse:ida"), store.balance(db, "purse:nobody"), store.audit(db)), (50, 0, [])
            )

    def test_no_purse_goes_below_zero_and_nothing_of_it_stays(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.book("a", {"purse:ida": -1, "outside:shop": 1})
        with self.store.read() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM entry").fetchone()[0], 0)
        self.assertTrue(self.book("a", {"purse:ida": 1, "outside:gifts": -1}))

    def test_a_booking_can_not_be_changed_or_deleted(self):
        self.book("a", {"purse:ida": 50, "outside:gifts": -50})
        for sql in ("UPDATE line SET coins=1", "DELETE FROM line", "DELETE FROM entry", "UPDATE entry SET what='x'"):
            with self.assertRaises(sqlite3.IntegrityError), self.store.write() as db:
                db.execute(sql)

    def test_the_audit_finds_what_somebody_changed_by_hand(self):
        self.book("a", {"purse:ida": 50, "outside:gifts": -50})
        with self.store.write() as db:
            db.execute("UPDATE balance SET coins=70 WHERE account='purse:ida'")
        with self.store.read() as db:
            self.assertEqual(store.audit(db), ["purse:ida is 20 off"])

    def test_a_write_is_undone_as_a_whole(self):
        with self.assertRaises(KeyboardInterrupt), self.store.write() as db:
            store.put(db, "a", 1)
            raise KeyboardInterrupt
        with self.store.read() as db:
            self.assertIsNone(store.get(db, "a"))
        with self.assertRaises(RuntimeError), self.store.write(), self.store.write():
            pass

    def test_a_reader_never_waits_and_sees_one_moment(self):
        with self.store.write() as db:
            store.put(db, "a", 1)
        seen = []
        with self.store.read() as mine:
            self.assertEqual(store.get(mine, "a"), 1)
            with self.store.write() as db:  # somebody writes while we look
                store.put(db, "a", 2)
                other = threading.Thread(target=lambda: seen.append(self.look()))
                other.start()
                other.join(5)
            self.assertEqual(store.get(mine, "a"), 1)
        self.assertEqual((seen, self.look()), ([1], 2))

    def look(self):
        with self.store.read() as db:
            return store.get(db, "a")

    def test_closing_waits_for_whoever_is_reading(self):
        """To close a connection in somebody else's hands can end the whole program, without a word."""
        reading, enough, found = threading.Event(), threading.Event(), []

        def read():
            with self.store.read() as db:
                db.execute("SELECT * FROM meta").fetchone()
                reading.set()
                enough.wait(5)
                found.append(store.get(db, "a"))

        with self.store.write() as db:
            store.put(db, "a", 1)
        reader, closer = threading.Thread(target=read), threading.Thread(target=self.store.close)
        reader.start()
        reading.wait(5)
        closer.start()
        closer.join(0.2)
        self.assertTrue(closer.is_alive())
        enough.set()
        reader.join(5)
        closer.join(5)
        self.assertEqual((closer.is_alive(), found), (False, [1]))

    def test_a_copy_is_whole_and_can_be_opened(self):
        self.book("a", {"purse:ida": 50, "outside:gifts": -50})
        self.store.backup(self.folder / "copy.db")
        copy = store.Store(self.folder / "copy.db")
        with copy.read() as db:
            self.assertEqual(store.balance(db, "purse:ida"), 50)
        copy.close()

    def test_another_program_opens_the_same_new_ledger_or_copy_at_the_same_moment(self):
        self.store.backup(self.folder / "copy.db")
        new = f"PRAGMA journal_mode=WAL; BEGIN IMMEDIATE; {store.SCHEMA.read_text()}; PRAGMA user_version=1;"
        for name, sql in (("copy.db", "BEGIN IMMEDIATE;"), ("new.db", new)):
            with self.subTest(name):
                opened, quicker = [], sqlite3.connect(self.folder / name, isolation_level=None)
                self.addCleanup(quicker.close)
                quicker.executescript(sql)
                slower = threading.Thread(target=lambda: opened.append(store.Store(self.folder / name)))
                slower.start()
                slower.join(0.3)
                self.assertEqual(opened, [])  # it waits
                quicker.execute("COMMIT")
                slower.join(20)
                self.assertEqual(len(opened), 1)
                opened[0].close()

    def test_something_else_is_no_ledger(self):
        Path(self.folder / "text").write_text("not a database, but long enough to be looked at" * 40)
        with self.assertRaises(store.WrongLedger):
            store.Store(self.folder / "text")
        other = sqlite3.connect(self.folder / "other.db")
        other.execute("CREATE TABLE a(b)")
        other.close()
        with self.assertRaises(store.WrongLedger):
            store.Store(self.folder / "other.db")


if __name__ == "__main__":
    unittest.main()
