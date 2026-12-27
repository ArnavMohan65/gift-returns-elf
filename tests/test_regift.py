import unittest
from datetime import date

from elf.box import BoxFile
from elf.brain import Action, Match, Plan
from elf.regift import TEMPLATE, find_givers, next_birthday, off_limits, parse_people, who_gave
from elf.rounds import make_rounds
from tests.helpers import FakeBox, FakeBrain, a_file, config, facts, new_store

LIST = """# name | birthday | likes | knows
Aunt Carol | May 2 | bingo | Susan
Susan | 30 January | gin |
Grandpa Joe | Feb 11 | fishing | Aunt Carol
Dave | Jan 5 | karaoke |
"""


class Rule(unittest.TestCase):
    """The rule that must never break."""

    def setUp(self):
        self.people, self.problems = parse_people(LIST)

    def never(self, file_name, given_by=None):
        givers = find_givers(who_gave(file_name, given_by, "Bass & Co"), self.people)
        return None if givers is None else set(off_limits(givers, self.people))

    def test_giver_and_everyone_who_knows_them(self):
        carols = {"Aunt Carol", "Susan", "Grandpa Joe"}
        self.assertEqual(self.never("fish from Aunt Carol.txt"), carols)
        self.assertEqual(self.never("fish-from-carol.jpg"), carols)
        self.assertEqual(self.never("fish.txt", "AUNT CAROL"), carols)
        self.assertEqual(self.never("fish from Susan.txt"), {"Susan", "Aunt Carol"})

    def test_file_name_beats_the_receipt(self):
        self.assertEqual(self.never("fish from Dave.txt", "Aunt Carol"), {"Dave"})
        self.assertEqual(self.never("receipt from Bass & Co.pdf", "Dave"), {"Dave"})
        self.assertIsNone(self.never("fish from Zoe.txt", "Dave"), "the owner knows better")

    def test_unknown_or_half_known_givers_block_it(self):
        for name in ("fish.txt", "fish from Zoe.txt", "fish from Dave and Zoe.txt"):
            self.assertIsNone(self.never(name), name)

    def test_two_givers_are_both_excluded(self):
        found = self.never("fish from Dave & Aunt Carol.txt")
        self.assertEqual(found, {"Dave", "Aunt Carol", "Susan", "Grandpa Joe"})

    def test_an_ambiguous_name_excludes_everyone_it_could_be(self):
        self.people, _ = parse_people(LIST + "Carol Smith | | |\n")
        self.assertLessEqual({"Aunt Carol", "Carol Smith"}, self.never("fish from Carol.txt"))

    def test_mistakes_in_the_list_are_reported(self):
        people, problems = parse_people("Dave | soonish | | Suzan\n| May 1 | |\nBo")
        self.assertEqual([p.name for p in people], ["Dave", "Bo"])
        self.assertEqual(len(problems), 3)
        self.assertEqual(self.problems, [])
        self.assertEqual(parse_people(TEMPLATE), ([], []))

    def test_birthdays(self):
        day = date(2026, 12, 31)
        self.assertEqual(next_birthday((1, 5), day), date(2027, 1, 5))
        self.assertEqual(next_birthday((12, 31), day), date(2027, 12, 31))
        self.assertEqual(next_birthday((2, 29), day), date(2027, 2, 28))
        self.assertIsNone(next_birthday(None, day))
        self.assertEqual(parse_people("Al | Feb 29")[0][0].birthday, (2, 29))


class RegiftRounds(unittest.TestCase):
    def setUp(self):
        self.config = config()
        self.store = new_store(self.config)
        self.alarms = []

    def go(self, box, brain):
        note = lambda name, when, command: self.alarms.append(when) or True  # noqa: E731
        return make_rounds(self.config, self.store, box, brain, note)

    def box(self, name="fish from Aunt Carol.txt", people=LIST):
        listed = (BoxFile("p", "People.txt", people, 10), people.encode())
        return FakeBox([a_file(name=name), listed])

    def test_gemini_never_sees_who_is_off_limits(self):
        brain = FakeBrain()
        self.assertTrue(self.go(self.box(), brain))
        self.assertEqual([c["name"] for c in brain.presents[0]["candidates"]], ["Dave"])
        self.assertNotIn("Carol", str(brain.presents))
        plan = self.store.gift("f1").regift
        self.assertEqual((plan["to"], plan["birthday"]), ("Dave", [1, 5]))
        self.assertEqual(len(self.store.gifts()), 1, "People.txt is not a receipt")

    def test_a_forbidden_choice_or_a_card_that_tells_is_thrown_away(self):
        for person, card in (("Aunt Carol", "Hi"), ("Nobody", "Hi"), ("Dave", "Aunt Carol's!")):
            brain = FakeBrain()
            brain.match_regifts = lambda presents, p=person, c=card: [
                Match(gift_id="f1", person=p, why="x", card=c)
            ]
            self.go(self.box(), brain)
            self.assertIsNone(self.store.gift("f1").regift)

    def test_unknown_giver_is_asked_about_until_the_file_is_renamed(self):
        box, brain = self.box("fish.txt"), FakeBrain()
        self.go(box, brain)
        self.assertIn("Who gave you this?", self.store.gift("f1").regift["stuck"])
        box.contents["f1"] = a_file(name="fish from Aunt Carol.txt")
        self.go(box, brain)
        self.assertEqual(self.store.gift("f1").regift["to"], "Dave")
        self.assertEqual(len(brain.reads), 1)

    def test_nobody_left_means_charity(self):
        self.go(self.box(people="Aunt Carol | | | Bo\nBo"), FakeBrain())
        self.assertEqual(self.store.gift("f1").regift["to"], "a charity shop")

    def test_changing_the_list_makes_a_new_plan(self):
        self.go(self.box(), FakeBrain())
        self.go(self.box(people=LIST.replace("Dave", "Raj")), FakeBrain())
        self.assertEqual(self.store.gift("f1").regift["to"], "Raj")

    def test_card_is_left_once_the_window_has_shut(self):
        # Closed on Dec 11, so the plan is real. Dave's birthday is 8 days off, then 7.
        box, brain = self.box(), FakeBrain(facts(return_window_days=10))
        self.go(box, brain)
        self.assertEqual(box.notes, [])
        self.assertEqual(self.alarms[-1].date(), date(2026, 12, 29))
        box = self.box(people=LIST.replace("Jan 5", "Jan 4"))
        self.go(box, brain)
        self.go(box, brain)
        ((_, name, note),) = box.notes
        self.assertEqual(name, "Regift to Dave by 2027-01-04 - fish from Aunt Carol.txt")
        self.assertIn("- Susan: knows Aunt Carol", note)

    def test_an_open_window_keeps_it_as_a_fallback(self):
        box = self.box()
        self.go(box, FakeBrain())
        self.assertEqual(box.notes, [])
        self.store.decide("f1", "regift")
        box = self.box(people=LIST.replace("Jan 5", "Jan 2"))
        self.go(box, FakeBrain())
        self.assertEqual(len(box.notes), 1, "choosing Regift makes it the plan at once")


class Refunds(unittest.TestCase):
    def chase(self, pile):
        actions = [
            Action(kind="chase", gift_id=p["gift_id"], subject="Refund", parts=["Where is it?"])
            for p in pile
        ]
        return Plan(actions=actions, diary="Hm.")

    def test_asked_for_once_after_ten_days(self):
        cfg = config()
        store, box, alarms = new_store(cfg), FakeBox([a_file()]), []
        go = lambda: make_rounds(cfg, store, box, brain, lambda n, w, c: alarms.append(w) or True)  # noqa: E731
        brain = FakeBrain()
        go()
        store.decide("f1", "done")
        brain.plan = self.chase
        go()
        self.assertEqual(box.notes, [], "too soon")
        self.assertEqual(alarms[-1].date(), date(2027, 1, 7))
        store._update("f1", sent_on="2026-12-18")
        go()
        go()
        self.assertEqual([n[1] for n in box.notes], ["Refund overdue - fish.txt"])
        self.assertEqual(store.gift("f1").draft_body, "Where is it?")
        store.decide("f1", "refunded")
        self.assertIsNone(store.gift("f1").sent_on)
        go()
        self.assertIsNone(alarms[-1])
