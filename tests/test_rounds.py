import unittest
from datetime import date

from elf.box import BoxError
from elf.brain import Action, BrainError, Plan, Unreadable
from elf.rounds import make_rounds
from tests.helpers import FakeBox, FakeBrain, a_file, config, facts, new_store


def every_action(pile):
    kinds = ("draft", "remind", "ask")
    actions = [
        Action(kind=k, gift_id=p["gift_id"], subject="Return", parts=[f"{k} text"])
        for p in pile
        for k in kinds
    ]
    return Plan(actions=actions, diary="Busy round.")


class Rounds(unittest.TestCase):
    def setUp(self):
        self.config = config()
        self.store = new_store(self.config)
        self.alarms = []

    def go(self, box, brain):
        def set_alarm(name, when, command):
            self.assertEqual(name, "elf-alarm-desk")
            self.assertIn(f"ELF_DATA={self.config.data_dir}", command[-1])
            self.alarms.append(when)
            return True

        return make_rounds(self.config, self.store, box, brain, set_alarm)

    def test_reads_drafts_reminds_and_sets_the_alarm(self):
        box, brain = FakeBox([a_file()]), FakeBrain(plan=every_action)
        self.assertTrue(self.go(box, brain))
        gift = self.store.gift("f1")
        self.assertEqual(gift.deadline, date(2026, 12, 31))
        self.assertEqual(gift.draft_body, "draft text")
        ((folder, name, note),) = box.notes
        self.assertEqual((folder, name), ("1/Reminders", "Return by 2026-12-31 - fish.txt"))
        self.assertTrue(note.startswith("remind text\n"))
        self.assertIn("December 31, 2026", note)
        self.assertIn("draft text", note, "even though the plan listed the reminder first")
        self.assertIsNone(gift.question, "a sure deadline needs no question")
        self.assertEqual(self.alarms[0].date(), date(2026, 12, 30))

    def test_second_round_does_not_repeat_itself(self):
        box, brain = FakeBox([a_file()]), FakeBrain(plan=every_action)
        self.go(box, brain)
        self.go(box, brain)
        self.assertEqual((len(brain.reads), len(brain.piles), len(box.notes)), (1, 1, 1))
        self.assertEqual(len(self.alarms), 1)

    def test_changed_receipt_is_reread_but_the_decision_stays(self):
        self.go(FakeBox([a_file()]), FakeBrain(plan=every_action))
        self.store.decide("f1", "return")
        brain = FakeBrain(facts(return_window_days=60))
        self.go(FakeBox([a_file(sha1="b")]), brain)
        gift = self.store.gift("f1")
        self.assertEqual((gift.decision, gift.deadline), ("return", date(2027, 1, 30)))

    def test_kept_gifts_are_left_alone(self):
        box, brain = FakeBox([a_file()]), FakeBrain()
        self.go(box, brain)
        self.store.decide("f1", "keep")
        brain.plan = every_action
        self.go(box, brain)
        self.assertEqual(len(brain.piles), 1)
        self.assertIsNone(self.alarms[-1])

    def test_removed_receipt_leaves_the_pile(self):
        self.go(FakeBox([a_file()]), FakeBrain())
        self.go(FakeBox([]), FakeBrain())
        self.assertEqual(self.store.gifts(), [])

    def test_made_up_gifts_and_repeat_actions_are_ignored(self):
        def rogue(pile):
            real = pile[0]["gift_id"]
            return Plan(
                actions=[
                    Action(kind="remind", gift_id="nope", subject=None, parts=["x"]),
                    Action(kind="remind", gift_id=real, subject=None, parts=["one"]),
                    Action(kind="remind", gift_id=real, subject=None, parts=["two"]),
                ],
                diary="Hm.",
            )

        box = FakeBox([a_file()])
        self.go(box, FakeBrain(plan=rogue))
        self.assertEqual([n[2].split("\n")[0] for n in box.notes], ["one"])

    def test_unmatched_quote_is_flagged(self):
        self.go(FakeBox([a_file()]), FakeBrain(checked=False))
        self.assertTrue(self.store.gift("f1").needs_check)

    def test_unreadable_and_non_receipts_do_not_stop_the_round(self):
        self.assertTrue(self.go(FakeBox([a_file()]), FakeBrain(Unreadable("HEIC"))))
        self.assertEqual(self.store.gift("f1").problem, "HEIC")
        self.go(FakeBox([a_file(sha1="b")]), FakeBrain(facts(is_receipt=False)))
        self.assertIn("doesn't look like", self.store.gift("f1").problem)

    def test_missing_folder_is_created(self):
        box = FakeBox(folder=None)
        self.go(box, FakeBrain())
        self.assertEqual(box.made, [("Returns Elf", "0")])

    def test_gemini_failure_is_recorded_and_retried_next_time(self):
        self.assertFalse(self.go(FakeBox([a_file()]), FakeBrain(BrainError("Gemini is busy"))))
        self.assertEqual(self.store.diary()[0]["kind"], "trouble")
        self.assertTrue(self.go(FakeBox([a_file()]), FakeBrain()))
        self.assertIsNotNone(self.store.gift("f1").facts)

    def test_failed_reminder_is_not_marked_as_sent(self):
        box = FakeBox([a_file()], fail_note=True)
        self.assertFalse(self.go(box, FakeBrain(plan=every_action)))
        self.assertIsNone(self.store.gift("f1").last_nag)
        self.assertEqual(self.store.gift("f1").draft_body, "draft text", "the draft survives")

    def test_box_down(self):
        box = FakeBox()
        box.files = lambda folder: (_ for _ in ()).throw(BoxError(503, "list a folder"))
        self.assertFalse(self.go(box, FakeBrain()))

    def test_no_connector_is_explained(self):
        self.assertFalse(make_rounds(self.config, self.store))
        self.assertIn("isn't a Sprite", self.store.diary()[0]["text"])
