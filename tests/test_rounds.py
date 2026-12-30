import sqlite3
import unittest
from datetime import UTC, date, timedelta

from elf.box import BoxError
from elf.brain import Action, BrainError, Plan, Unreadable
from elf.rounds import FOLDERS, REMINDERS, TRY_AGAIN, make_rounds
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
            self.assertIn("--woken-by alarm", command[-1])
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

    def test_moving_a_receipt_in_box_is_a_decision(self):
        box, brain = FakeBox([a_file()]), FakeBrain(plan=every_action)
        self.go(box, brain)
        self.assertEqual({n for n, home in box.made if home == "1"}, {*FOLDERS.values(), REMINDERS})
        for folder, decision in (("Sent back", "done"), ("Keep", "keep"), ("Return", "return")):
            box.where["f1"] = f"1/{folder}"
            self.go(box, brain)
            self.assertEqual(self.store.gift("f1").decision, decision)
        self.store.decide("f1", "keep")
        self.go(box, brain)
        self.assertEqual(self.store.gift("f1").decision, "keep", "a later choice on the page wins")
        del box.where["f1"]
        self.go(box, brain)
        self.assertEqual(self.store.gift("f1").decision, "undecided")
        self.assertEqual(len(brain.reads), 1, "moving a receipt doesn't mean reading it again")

    def test_return_folder_puts_the_message_in_box_once(self):
        # 31 days left, so no reminder is due and only the folder can cause a note.
        brain = FakeBrain(facts(return_window_days=58), plan=every_action)
        box = FakeBox([a_file()])
        self.go(box, brain)
        self.assertEqual(box.notes, [])
        box.where["f1"] = "1/Return"
        self.go(box, brain)
        self.go(box, brain)
        ((folder, name, note),) = box.notes
        self.assertEqual((folder, name), ("1/Reminders", "Return by 2027-01-28 - fish.txt"))
        self.assertIn("draft text", note)

    def test_return_without_a_date_still_gets_its_message(self):
        brain = FakeBrain(facts(return_window_days=None), plan=every_action)
        box = FakeBox([a_file()])
        box.where["f1"] = "1/Return"
        self.go(box, brain)
        self.go(box, brain)
        self.assertEqual([n[1] for n in box.notes], ["Return, date unknown - fish.txt"])

    def test_failed_message_is_tried_again(self):
        brain = FakeBrain(facts(return_window_days=58), plan=every_action)
        box = FakeBox([a_file()], fail_note=True)
        self.go(box, brain)
        box.where["f1"] = "1/Return"
        self.assertFalse(self.go(box, brain))
        box.fail_note = False
        self.assertTrue(self.go(box, brain))
        self.assertEqual(len(box.notes), 1)

    def test_diary_says_when_an_alarm_woke_him(self):
        make_rounds(self.config, self.store, FakeBox(), FakeBrain(), lambda *_: True, "alarm")
        self.assertIn("woke", [d["kind"] for d in self.store.diary()])
        self.go(FakeBox(), FakeBrain())
        self.assertEqual([d["kind"] for d in self.store.diary()].count("woke"), 1)

    def test_older_databases_are_upgraded(self):
        self.go(FakeBox([a_file()]), FakeBrain())
        with sqlite3.connect(self.config.db_path) as db:
            db.execute("ALTER TABLE gifts DROP COLUMN place")
            db.execute("ALTER TABLE gifts DROP COLUMN noted")
        gift = new_store(self.config).gift("f1")
        self.assertEqual((gift.place, gift.noted), ("undecided", False))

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
        self.assertEqual(box.made[0], ("Returns Elf", "0"))

    def test_gemini_failure_is_recorded_and_retried_next_time(self):
        self.assertFalse(self.go(FakeBox([a_file()]), FakeBrain(BrainError("Gemini is busy"))))
        newest = [line["kind"] for line in self.store.diary()[:2]]
        self.assertEqual(newest, ["alarm", "trouble"], "what went wrong, then when he'll retry")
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

    def test_a_failed_alarm_round_is_tried_again_soon(self):
        # It happened: his first real alarm met a Box error and the reminder was 8 hours late.
        self.go(FakeBox([a_file()]), FakeBrain())
        usual = self.alarms[-1]
        down = FakeBox([a_file()])
        down.files = lambda folder: (_ for _ in ()).throw(BoxError(500, "list a folder"))
        now = self.config.now().astimezone(UTC).replace(second=0, microsecond=0)
        for minutes in TRY_AGAIN:
            self.assertFalse(self.go(down, FakeBrain()))
            self.assertEqual(self.alarms[-1], now + timedelta(minutes=minutes))
        self.go(down, FakeBrain())
        self.assertEqual(self.alarms[-1], usual, "he gives up until the daily look")
        ring = lambda name, when, command: self.alarms.append(when) or True  # noqa: E731
        make_rounds(self.config, self.store, down, FakeBrain(), ring, "daily")
        self.assertEqual(self.alarms[-1], now + timedelta(minutes=TRY_AGAIN[0]))
        self.assertTrue(self.go(FakeBox([a_file()]), FakeBrain()))
        self.assertEqual(self.alarms[-1], usual, "back to normal once it works")

    def test_no_connector_is_explained(self):
        made = make_rounds(self.config, self.store, set_alarm=lambda *_: True)
        self.assertFalse(made)
        self.assertIn("isn't a Sprite", str(self.store.diary()))
