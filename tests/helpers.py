import tempfile
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

from elf.box import BoxError, BoxFile
from elf.brain import Match, Plan
from elf.config import Config
from elf.facts import ReceiptFacts
from elf.regift import PEOPLE_FILE
from elf.store import Store

QUOTE = "Return within 30 days of purchase."


class FixedDay(Config):
    """A config whose clock is stopped at 10:00 on a chosen day."""

    def now(self):
        from datetime import datetime

        return datetime(2026, 12, 28, 10, 0, tzinfo=self.tz)


def config(mode="desk", **more):
    folder = Path(tempfile.mkdtemp(prefix="elf-test-"))
    return FixedDay(mode=mode, data_dir=folder, tz=ZoneInfo("UTC"), **more)


def facts(**changes):
    values = dict(
        is_receipt=True,
        item="Singing fish",
        merchant="Bass & Co",
        order_number="BC-1",
        price="$24.00",
        purchased_on=date(2026, 12, 1),
        delivered_on=None,
        return_by=None,
        return_window_days=30,
        window_starts="purchase",
        holiday_return_by=None,
        holiday_from=None,
        holiday_to=None,
        warranty_months=None,
        policy_quote=QUOTE,
        motif="toy",
    )
    return ReceiptFacts(**(values | changes))


class FakeBox:
    def __init__(self, files=(), folder="1", fail_note=False):
        self.contents = {f.id: (f, body) for f, body in files}
        self.folder, self.fail_note = folder, fail_note
        self.notes, self.made = [], []
        self.where = {}  # file ID to folder ID, for files the owner has moved

    def folder_id(self, name, parent="0"):
        return self.folder if parent == "0" else self.folders(parent).get(name)

    def folders(self, parent="0"):
        return {name: f"{parent}/{name}" for name, home in self.made if home == parent}

    def make_folder(self, name, parent="0"):
        self.made.append((name, parent))
        return "1" if parent == "0" else f"{parent}/{name}"

    def files(self, folder_id):
        return [f for f, _ in self.contents.values() if self.where.get(f.id, "1") == folder_id]

    def download(self, file):
        return self.contents[file.id][1]

    def leave_note(self, folder_id, name, text):
        if name == PEOPLE_FILE:
            self.template = text
            return
        if self.fail_note:
            raise BoxError(403, "save a reminder")
        self.notes.append((folder_id, name, text))


class FakeBrain:
    def __init__(self, reading=None, checked=True, plan=None):
        self.reading, self.checked = reading or facts(), checked
        self.plan = plan or (lambda pile: Plan(actions=[], diary="All quiet."))
        self.reads, self.piles = [], []

    def read_receipt(self, name, body, longest=None):
        self.reads.append(name)
        self.longest = longest
        if isinstance(self.reading, Exception):
            raise self.reading
        return self.reading, self.checked

    def match_regifts(self, presents):
        self.presents = presents
        return [
            Match(gift_id=p["gift_id"], person=p["candidates"][0]["name"], why="Suits.", card="Hi!")
            for p in presents
        ]

    def plan_round(self, pile):
        self.piles.append(pile)
        return self.plan(pile)


def a_file(id="f1", sha1="a", name="fish.txt"):
    return (BoxFile(id, name, sha1, 10), b"receipt")


def new_store(cfg):
    return Store(cfg.db_path)
