"""Fill a throwaway demo database for looking at the page without any connector.

ELF_DATA=/tmp/elf-look python -m tests.seed_demo && ELF_DATA=/tmp/elf-look python -m elf serve demo
"""

from datetime import date
from pathlib import Path

from elf import config
from elf.box import BoxFile
from elf.brain import Action, Plan
from elf.rounds import make_rounds
from elf.store import Store
from tests.helpers import FakeBox, FakeBrain, facts

SAMPLES = Path(__file__).parent.parent / "samples"
READINGS = {
    "01": facts(item="Singing wall fish", purchased_on=date(2026, 12, 5)),
    "02": facts(
        item="Bubbling foot spa",
        merchant="Sole Mates Home Spa",
        price="$59.95",
        window_starts="delivery",
        delivered_on=date(2026, 12, 14),
        motif="kitchen",
        warranty_months=12,
    ),
    "03": facts(
        item="Reindeer onesie",
        merchant="Antler & Sons",
        return_by=date(2027, 1, 31),
        motif="sock",
    ),
    "04": facts(
        item="Karaoke toaster",
        merchant="Crumb Electrical",
        purchased_on=date(2026, 12, 18),
        return_window_days=28,
        motif="gadget",
    ),
    "05": facts(
        item="Candle, “Uncle's Garage”",
        merchant="Wick'd Little Shop",
        return_window_days=None,
        policy_quote="no refunds without this slip",
        motif="candle",
    ),
    "06": facts(
        item="Deluxe nose hair kit",
        merchant="Groomsmith",
        purchased_on=date(2026, 12, 2),
        return_window_days=21,
        motif="present",
    ),
    "07": facts(item="Light-up goose lamp", price="$39.00", return_window_days=58, motif="gadget"),
    "08": facts(
        item="Yodelling pickle",
        merchant="The Brine Barn",
        price="$18.50",
        purchased_on=date(2026, 12, 20),
        motif="toy",
    ),
    "09": facts(
        item="Inflatable moose head",
        merchant="Moose & Mortgage",
        price="$52.00",
        return_window_days=60,
        motif="present",
    ),
}


class SampleBrain(FakeBrain):
    def read_receipt(self, name, body, longest=None):
        text = body.decode("utf-8", errors="ignore")
        tag = text.split("love from ")[1].strip() if "love from " in text else None
        return READINGS[name[:2]].model_copy(update={"given_by": tag}), True


def plan(pile):
    actions = []
    for p in pile:
        if p["needs_draft"]:
            text = (
                f"Hello,\n\nI'd like to return the {p['item'].lower()}.\n\nThank you,\n[your name]"
            )
            actions.append(
                Action(
                    kind="draft",
                    gift_id=p["gift_id"],
                    subject=f"Return: {p['item']}",
                    parts=text.split("\n\n"),
                )
            )
        if p["needs_question"]:
            actions.append(
                Action(
                    kind="ask",
                    gift_id=p["gift_id"],
                    subject=None,
                    parts=["Does the shop's website give a return window?"],
                )
            )
    return Plan(
        actions=actions, diary="A pile of regrets. I've written to the shops, just in case."
    )


if __name__ == "__main__":
    settings = config.load(config.DEMO)
    store = Store(settings.db_path)
    paths = [*sorted(SAMPLES.rglob("0*")), SAMPLES / "People.txt"]
    box = FakeBox([(BoxFile(p.stem, p.name, p.stem, 1), p.read_bytes()) for p in paths])
    brain = SampleBrain(plan=plan)
    make_rounds(settings, store, box, brain, lambda *_: True)
    box.where = {p.stem: f"1/{p.parent.name}" for p in paths if p.parent != SAMPLES}
    make_rounds(settings, store, box, brain, lambda *_: True)
    print("seeded", settings.db_path)
