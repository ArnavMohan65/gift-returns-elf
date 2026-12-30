"""SQLite on the Sprite's disk, so the pile survives sleeping and waking."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from .facts import ReceiptFacts

LONGEST_ROUND = timedelta(minutes=10)  # the automations are stopped after this
DECISIONS = ("undecided", "keep", "return", "done", "refunded", "regift")

SCHEMA = """
CREATE TABLE IF NOT EXISTS gifts (
  id TEXT PRIMARY KEY, file_name TEXT NOT NULL, sha1 TEXT NOT NULL,
  facts TEXT, problem TEXT, deadline TEXT, basis TEXT,
  needs_check INTEGER NOT NULL DEFAULT 0,
  decision TEXT NOT NULL DEFAULT 'undecided',
  draft_subject TEXT, draft_body TEXT, question TEXT, last_nag INTEGER,
  place TEXT NOT NULL DEFAULT 'undecided', noted INTEGER NOT NULL DEFAULT 0,
  regift TEXT, regift_noted INTEGER NOT NULL DEFAULT 0,
  sent_on TEXT, chased INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS diary (
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tries (day TEXT NOT NULL, visitor TEXT NOT NULL);
"""

# Columns added after the first deploy, for databases that already exist.
ADDED = {
    "place": "TEXT NOT NULL DEFAULT 'undecided'",
    "noted": "INTEGER NOT NULL DEFAULT 0",
    "regift": "TEXT",
    "regift_noted": "INTEGER NOT NULL DEFAULT 0",
    "sent_on": "TEXT",
    "chased": "INTEGER NOT NULL DEFAULT 0",
}


@dataclass
class Gift:
    id: str
    file_name: str
    sha1: str
    facts: ReceiptFacts | None
    problem: str | None
    deadline: date | None
    basis: str
    needs_check: bool
    decision: str
    draft_subject: str | None
    draft_body: str | None
    question: str | None
    last_nag: int | None
    place: str  # which Box folder it was last seen in, as a decision
    noted: bool  # whether its message to the shop has been left in Box
    regift: dict | None  # who could have it instead, or why nobody can yet
    regift_noted: bool
    sent_on: date | None  # when the wait for a refund began
    chased: bool


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self._db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)
            there = {row["name"] for row in db.execute("PRAGMA table_info(gifts)")}
            for name in ADDED.keys() - there:
                db.execute(f"ALTER TABLE gifts ADD COLUMN {name} {ADDED[name]}")

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def gifts(self) -> list[Gift]:
        with self._db() as db:
            rows = db.execute("SELECT * FROM gifts ORDER BY deadline IS NULL, deadline, id")
            return [_gift(r) for r in rows]

    def gift(self, gift_id: str) -> Gift | None:
        with self._db() as db:
            row = db.execute("SELECT * FROM gifts WHERE id = ?", (gift_id,)).fetchone()
        return _gift(row) if row else None

    def save_read(
        self,
        gift_id: str,
        file_name: str,
        sha1: str,
        facts: ReceiptFacts | None,
        problem: str | None = None,
        deadline: date | None = None,
        basis: str = "",
        needs_check: bool = False,
    ) -> None:
        """Record a fresh reading. The owner's decision is kept; old drafts are not."""
        with self._db() as db:
            db.execute(
                """INSERT INTO gifts
                     (id, file_name, sha1, facts, problem, deadline, basis, needs_check)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET
                     file_name = excluded.file_name, sha1 = excluded.sha1,
                     facts = excluded.facts, problem = excluded.problem,
                     deadline = excluded.deadline, basis = excluded.basis,
                     needs_check = excluded.needs_check, draft_subject = NULL,
                     draft_body = NULL, question = NULL, last_nag = NULL, noted = 0, regift = NULL,
                     regift_noted = 0""",
                (
                    gift_id,
                    file_name,
                    sha1,
                    facts.model_dump_json() if facts else None,
                    problem,
                    deadline.isoformat() if deadline else None,
                    basis,
                    int(needs_check),
                ),
            )

    def forget_missing(self, present: set[str]) -> list[str]:
        """Drop gifts whose receipt is no longer in Box."""
        gone = [g for g in self.gifts() if g.id not in present]
        with self._db() as db:
            db.executemany("DELETE FROM gifts WHERE id = ?", [(g.id,) for g in gone])
        return [g.file_name for g in gone]

    def decide(self, gift_id: str, decision: str) -> bool:
        if decision not in DECISIONS:
            raise ValueError(f"unknown decision {decision!r}")
        return self._decide(gift_id, decision)

    def move(self, gift_id: str, place: str) -> bool:
        """The owner moved the receipt in Box, which is a decision too."""
        if place not in DECISIONS:
            raise ValueError(f"unknown place {place!r}")
        return self._decide(gift_id, place, place=place)

    def _decide(self, gift_id: str, decision: str, **values: str) -> bool:
        if decision != "done":
            values |= {"sent_on": None, "chased": 0}
        return self._update(gift_id, decision=decision, **values)

    def rename(self, gift_id: str, file_name: str) -> bool:
        """The file name may say who gave the gift, so any plan for it starts again."""
        return self._update(gift_id, file_name=file_name, regift=None, regift_noted=0)

    def save_regift(self, gift_id: str, plan: dict) -> bool:
        return self._update(gift_id, regift=json.dumps(plan), regift_noted=0)

    def save_regift_noted(self, gift_id: str) -> bool:
        return self._update(gift_id, regift_noted=1)

    def forget_regifts(self) -> None:
        with self._db() as db:
            db.execute("UPDATE gifts SET regift = NULL, regift_noted = 0")

    def start_refund_clocks(self, today: date) -> None:
        with self._db() as db:
            db.execute(
                "UPDATE gifts SET sent_on = ? WHERE decision = 'done' AND sent_on IS NULL",
                (today.isoformat(),),
            )

    def save_chase(self, gift_id: str, subject: str, body: str) -> bool:
        return self._update(gift_id, draft_subject=subject, draft_body=body, chased=1)

    def save_draft(self, gift_id: str, subject: str, body: str) -> bool:
        return self._update(gift_id, draft_subject=subject, draft_body=body)

    def save_question(self, gift_id: str, question: str) -> bool:
        return self._update(gift_id, question=question)

    def save_nag(self, gift_id: str, threshold: int) -> bool:
        return self._update(gift_id, last_nag=threshold, noted=1)

    def save_noted(self, gift_id: str) -> bool:
        return self._update(gift_id, noted=1)

    def _update(self, gift_id: str, **values: object) -> bool:
        columns = ", ".join(f"{name} = ?" for name in values)
        with self._db() as db:
            done = db.execute(
                f"UPDATE gifts SET {columns} WHERE id = ?",  # names come from this class only
                (*values.values(), gift_id),
            )
            return done.rowcount == 1

    def write_diary(self, kind: str, text: str) -> None:
        now = datetime.now(UTC).isoformat(timespec="seconds")
        with self._db() as db:
            db.execute("INSERT INTO diary (at, kind, text) VALUES (?, ?, ?)", (now, kind, text))

    def diary(self, limit: int = 30) -> list[dict[str, str]]:
        with self._db() as db:
            rows = db.execute(
                "SELECT at, kind, text FROM diary ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def wakes(self, limit: int = 8) -> tuple[dict[str, int], list[dict]]:
        """How often each "woke" line was written, and what followed the latest ones."""
        with self._db() as db:
            counts = db.execute(
                "SELECT text, COUNT(*) AS n FROM diary WHERE kind = 'woke' GROUP BY text"
            ).fetchall()
            latest = db.execute(
                "SELECT id, at, text FROM diary WHERE kind = 'woke' ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            first = latest[-1]["id"] if latest else 0
            after = db.execute(
                "SELECT id, at, kind, text FROM diary WHERE id > ? AND kind != 'woke' ORDER BY id",
                (first,),
            ).fetchall()
        shown, before = [], None
        for woke in latest:
            # Later rounds may have been started by hand, so stop where the automation must have.
            end = (datetime.fromisoformat(woke["at"]) + LONGEST_ROUND).isoformat()
            did = [
                {"kind": line["kind"], "text": line["text"]}
                for line in after
                if line["id"] > woke["id"]
                and (before is None or line["id"] < before)
                and line["at"] <= end
            ]
            shown.append({"at": woke["at"], "text": woke["text"], "did": did})
            before = woke["id"]
        return {row["text"]: row["n"] for row in counts}, shown

    def set_meta(self, key: str, value: object) -> None:
        with self._db() as db:
            db.execute("REPLACE INTO meta (key, value) VALUES (?, ?)", (key, json.dumps(value)))

    def meta(self, key: str) -> object | None:
        with self._db() as db:
            row = db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return json.loads(row["value"]) if row else None

    def take_try(self, day: date, visitor: str, daily: int, per_visitor: int) -> bool:
        """Spend one public try. Counted in one transaction so bursts can't slip past."""
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM tries WHERE day <> ?", (day.isoformat(),))
            total = db.execute("SELECT COUNT(*) FROM tries").fetchone()[0]
            mine = db.execute(
                "SELECT COUNT(*) FROM tries WHERE visitor = ?", (visitor,)
            ).fetchone()[0]
            if total >= daily or mine >= per_visitor:
                return False
            db.execute("INSERT INTO tries VALUES (?, ?)", (day.isoformat(), visitor))
            return True


def _gift(row: sqlite3.Row) -> Gift:
    values = dict(row)
    facts, deadline = values["facts"], values["deadline"]
    values["facts"] = ReceiptFacts.model_validate_json(facts) if facts else None
    values["deadline"] = date.fromisoformat(deadline) if deadline else None
    values["basis"] = values["basis"] or ""
    values["needs_check"] = bool(values["needs_check"])
    for flag in ("noted", "regift_noted", "chased"):
        values[flag] = bool(values[flag])
    values["regift"] = json.loads(values["regift"]) if values["regift"] else None
    values["sent_on"] = date.fromisoformat(values["sent_on"]) if values["sent_on"] else None
    return Gift(**values)
