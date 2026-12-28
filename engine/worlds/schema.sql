-- The ledger of one world: everything that has happened in it, and everything that is still to come.
-- `t` is the world's own time and `at` the real clock, both in milliseconds. See When in steps.py.

CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL) STRICT, WITHOUT ROWID;

-- == Money. Whole coins. Every booking adds up to zero, and only record() in store.py writes here. ==

CREATE TABLE entry(
  id INTEGER PRIMARY KEY, key TEXT NOT NULL UNIQUE, what TEXT NOT NULL,
  at INTEGER NOT NULL, t INTEGER NOT NULL, clock TEXT NOT NULL, day INTEGER NOT NULL) STRICT;
CREATE TABLE line(
  entry INTEGER NOT NULL REFERENCES entry(id), account TEXT NOT NULL,
  coins INTEGER NOT NULL CHECK(coins <> 0), after INTEGER NOT NULL, words TEXT NOT NULL,
  PRIMARY KEY(entry, account)) STRICT, WITHOUT ROWID;
CREATE INDEX line_account ON line(account, entry);
CREATE TABLE balance(
  account TEXT PRIMARY KEY, coins INTEGER NOT NULL,
  CHECK(coins >= 0 OR account LIKE 'outside:%')) STRICT, WITHOUT ROWID;
CREATE TRIGGER entry_stays BEFORE UPDATE ON entry BEGIN SELECT raise(ABORT, 'a booking is never changed'); END;
CREATE TRIGGER entry_never_goes BEFORE DELETE ON entry BEGIN SELECT raise(ABORT, 'a booking is never deleted'); END;
CREATE TRIGGER line_stays BEFORE UPDATE ON line BEGIN SELECT raise(ABORT, 'a booking is never changed'); END;
CREATE TRIGGER line_never_goes BEFORE DELETE ON line BEGIN SELECT raise(ABORT, 'a booking is never deleted'); END;

-- == People ==

CREATE TABLE person(
  id TEXT PRIMARY KEY, place TEXT NOT NULL,
  has_room INTEGER NOT NULL DEFAULT 1, unpaid INTEGER NOT NULL DEFAULT 0,     -- nights of rent they owe
  energy REAL NOT NULL, energy_t INTEGER NOT NULL,                            -- how much there was at that moment
  activity TEXT NOT NULL DEFAULT 'up', since INTEGER NOT NULL, until INTEGER, detail TEXT NOT NULL DEFAULT '{}',
  feeling TEXT NOT NULL DEFAULT '', thought TEXT NOT NULL DEFAULT '', thought_at INTEGER,
  looked INTEGER NOT NULL DEFAULT 0,                                          -- when their last look was over
  next_look INTEGER,                                                          -- when they look up by themselves
  not_before INTEGER NOT NULL DEFAULT 0,                                      -- after a failed look: not earlier than this
  wasted INTEGER NOT NULL DEFAULT 0, garbled INTEGER NOT NULL DEFAULT 0,      -- looks in a row that brought nothing
  read_news INTEGER NOT NULL DEFAULT 0) STRICT, WITHOUT ROWID;

-- What wakes somebody. One row for each reason and what it's about.
CREATE TABLE wake(
  who TEXT NOT NULL REFERENCES person(id), reason TEXT NOT NULL, ref TEXT NOT NULL DEFAULT '', due INTEGER NOT NULL,
  PRIMARY KEY(who, reason, ref)) STRICT, WITHOUT ROWID;

-- What somebody saw or heard, or what happened to them, in words said to them.
CREATE TABLE news(
  id INTEGER PRIMARY KEY, who TEXT NOT NULL REFERENCES person(id), at INTEGER NOT NULL, t INTEGER NOT NULL,
  kind TEXT NOT NULL, words TEXT NOT NULL, said TEXT, by TEXT) STRICT;
CREATE INDEX news_who ON news(who, id);

CREATE TABLE memory(
  id INTEGER PRIMARY KEY, who TEXT NOT NULL REFERENCES person(id), about TEXT NOT NULL,
  note TEXT NOT NULL, at INTEGER NOT NULL, t INTEGER NOT NULL) STRICT;
CREATE INDEX memory_who ON memory(who, about);

-- What somebody knows from the story, before anything has happened.
CREATE TABLE fact(who TEXT NOT NULL REFERENCES person(id), n INTEGER NOT NULL, what TEXT NOT NULL,
  PRIMARY KEY(who, n)) STRICT, WITHOUT ROWID;

-- == Looks ==
-- asking -> answered (stored before anything is done) -> done. Or failed.

CREATE TABLE look(
  id TEXT PRIMARY KEY, who TEXT NOT NULL REFERENCES person(id), n INTEGER NOT NULL,
  at INTEGER NOT NULL, t INTEGER NOT NULL, clock TEXT NOT NULL, day INTEGER NOT NULL,
  why TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('asking','answered','done','failed')),
  seen TEXT NOT NULL,                                                         -- up to where the page has shown things
  answer TEXT, feeling TEXT, thought TEXT, failed TEXT,
  tries INTEGER NOT NULL DEFAULT 0, tokens_in INTEGER NOT NULL DEFAULT 0, tokens_out INTEGER NOT NULL DEFAULT 0,
  seconds REAL NOT NULL DEFAULT 0, cost REAL, model TEXT, UNIQUE(who, n)) STRICT, WITHOUT ROWID;
CREATE INDEX look_open ON look(who) WHERE state IN ('asking','answered');
CREATE INDEX look_day ON look(day);
CREATE INDEX look_t ON look(t);

CREATE TABLE step(
  look TEXT NOT NULL REFERENCES look(id), n INTEGER NOT NULL, op TEXT NOT NULL, body TEXT NOT NULL,
  state TEXT NOT NULL CHECK(state IN ('started','ok','no','cut_off')), said TEXT NOT NULL DEFAULT '',
  shows TEXT NOT NULL DEFAULT '',                                             -- longer things they get to read: a note, an output
  at INTEGER NOT NULL, t INTEGER NOT NULL, clock TEXT NOT NULL,
  PRIMARY KEY(look, n)) STRICT, WITHOUT ROWID;

-- == Talk ==

CREATE TABLE chat(id TEXT PRIMARY KEY, name TEXT, made INTEGER NOT NULL, closed INTEGER) STRICT, WITHOUT ROWID;
CREATE UNIQUE INDEX chat_name ON chat(name COLLATE NOCASE) WHERE name IS NOT NULL AND closed IS NULL;
CREATE TABLE member(
  chat TEXT NOT NULL REFERENCES chat(id), who TEXT NOT NULL REFERENCES person(id),
  read_message INTEGER NOT NULL DEFAULT 0, gone INTEGER, PRIMARY KEY(chat, who)) STRICT, WITHOUT ROWID;
CREATE TABLE message(
  id INTEGER PRIMARY KEY, chat TEXT NOT NULL REFERENCES chat(id), who TEXT NOT NULL REFERENCES person(id),
  at INTEGER NOT NULL, t INTEGER NOT NULL, clock TEXT NOT NULL, say TEXT NOT NULL) STRICT;
CREATE INDEX message_chat ON message(chat, id);
CREATE INDEX message_who ON message(who, id);

-- == Jobs ==
-- by: 'world' from the world's own list, 'you' from the watcher, else the person who pays for it.

CREATE TABLE job(
  id TEXT PRIMARY KEY, n INTEGER NOT NULL UNIQUE, what TEXT NOT NULL, pay INTEGER NOT NULL CHECK(pay > 0), by TEXT NOT NULL,
  state TEXT NOT NULL CHECK(state IN ('open','taken','handed_in','paid','taken_down')),
  who TEXT, work TEXT, why TEXT, changed INTEGER NOT NULL, again INTEGER, back INTEGER) STRICT, WITHOUT ROWID;

-- == What the watcher sees ==

CREATE TABLE event(
  id INTEGER PRIMARY KEY, at INTEGER NOT NULL, t INTEGER NOT NULL, clock TEXT NOT NULL, kind TEXT NOT NULL,
  who TEXT, to_whom TEXT, place TEXT, words TEXT NOT NULL, said TEXT) STRICT;
CREATE INDEX event_place ON event(place, kind, id);

-- What the clock has done already: rent for a day, new jobs in the morning.
CREATE TABLE daily(name TEXT NOT NULL, date TEXT NOT NULL, t INTEGER NOT NULL, PRIMARY KEY(name, date)) STRICT, WITHOUT ROWID;
