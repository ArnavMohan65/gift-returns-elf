import re
import unittest
from datetime import UTC, date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

from elf.dates import DAILY_LOOK, nag_due, next_alarm, next_wake, work_out_deadline
from tests.helpers import facts


class Deadlines(unittest.TestCase):
    def test_counts_from_purchase(self):
        found = work_out_deadline(facts())
        self.assertEqual(found.on, date(2026, 12, 31))
        self.assertFalse(found.needs_check)

    def test_counts_from_delivery_when_the_policy_says_so(self):
        found = work_out_deadline(facts(window_starts="delivery", delivered_on=date(2026, 12, 9)))
        self.assertEqual(found.on, date(2027, 1, 8))
        self.assertFalse(found.needs_check)

    def test_missing_delivery_date_uses_the_earlier_date_and_says_so(self):
        found = work_out_deadline(facts(window_starts="delivery"))
        self.assertEqual(found.on, date(2026, 12, 31))
        self.assertTrue(found.needs_check)

    def test_printed_date_beats_a_later_window(self):
        found = work_out_deadline(facts(return_by=date(2026, 12, 20)))
        self.assertEqual(found.on, date(2026, 12, 20))

    def test_holiday_extension_applies_only_to_covered_purchases(self):
        holiday = dict(
            holiday_return_by=date(2027, 1, 31),
            holiday_from=date(2026, 11, 1),
            holiday_to=date(2026, 12, 25),
        )
        self.assertEqual(work_out_deadline(facts(**holiday)).on, date(2027, 1, 31))
        early = work_out_deadline(facts(purchased_on=date(2026, 10, 20), **holiday))
        self.assertEqual(early.on, date(2026, 11, 19))

    def test_holiday_extension_never_shortens_a_window(self):
        found = work_out_deadline(facts(return_window_days=90, holiday_return_by=date(2027, 1, 5)))
        self.assertEqual(found.on, date(2027, 3, 1))

    def test_no_policy_means_no_date(self):
        found = work_out_deadline(facts(return_window_days=None))
        self.assertIsNone(found.on)
        self.assertTrue(found.needs_check)

    def test_absurd_dates_are_flagged(self):
        for odd in (date(2099, 1, 1), date(2026, 1, 1)):
            self.assertTrue(work_out_deadline(facts(return_by=odd)).needs_check)

    def test_year_end_and_leap_day(self):
        found = work_out_deadline(facts(purchased_on=date(2028, 1, 30)))
        self.assertEqual(found.on, date(2028, 2, 29))


class Reminders(unittest.TestCase):
    today = date(2026, 12, 28)

    def test_each_threshold_fires_once(self):
        on = date(2026, 12, 31)
        self.assertEqual(nag_due(on, self.today, None), 3)
        self.assertEqual(nag_due(on, self.today, 7), 3)
        self.assertIsNone(nag_due(on, self.today, 3))
        self.assertEqual(nag_due(on, date(2026, 12, 31), 1), 0)

    def test_quiet_when_far_off_expired_or_unknown(self):
        self.assertIsNone(nag_due(date(2027, 2, 1), self.today, None))
        self.assertIsNone(nag_due(date(2026, 12, 27), self.today, None))
        self.assertIsNone(nag_due(None, self.today, None))

    def test_alarm_is_the_soonest_future_reminder_in_utc(self):
        now = datetime(2026, 12, 28, 10, 0, tzinfo=UTC)
        when = next_alarm(
            [date(2027, 1, 10), date(2026, 12, 30)], now, ZoneInfo("America/New_York")
        )
        self.assertEqual(when, datetime(2026, 12, 29, 14, 0, tzinfo=UTC))
        self.assertIsNone(next_alarm([date(2026, 12, 1)], now, ZoneInfo("UTC")))


class NextWake(unittest.TestCase):
    def test_whichever_comes_first(self):
        now = datetime(2026, 12, 30, 15, 0, tzinfo=UTC)
        alarm = datetime(2027, 1, 1, 9, 0, tzinfo=UTC)
        look = datetime(2026, 12, 30, 17, 0, tzinfo=UTC)
        self.assertEqual(next_wake(alarm, time(17), now), (look, "daily"))
        self.assertEqual(next_wake(None, time(17), now), (look, "daily"))
        late = datetime(2026, 12, 31, 17, 0, tzinfo=UTC)
        self.assertEqual(next_wake(alarm, time(17), late), (alarm, "alarm"))
        self.assertEqual(next_wake(now, time(17), now), (look, "daily"), "it has just rung")

    def test_the_page_and_the_automations_agree(self):
        script = (Path(__file__).parent.parent / "scripts/install-on-sprite").read_text()
        hour = re.search(r'--cron "\$2 (\d+) \* \* \*"', script).group(1)
        minutes = dict(re.findall(r"^daily (\w+) (\d+)$", script, re.M))
        set_there = {mode: time(int(hour), int(minute)) for mode, minute in minutes.items()}
        self.assertEqual(set_there, DAILY_LOOK)
