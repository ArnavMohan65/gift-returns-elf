"""Return deadlines. Plain arithmetic only: the model never decides a date."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from .facts import ReceiptFacts

NAG_DAYS = (7, 3, 1, 0)
NAG_HOUR = 9
# When each daily look starts, in UTC. scripts/install-on-sprite sets the automations.
DAILY_LOOK = {"demo": time(17, 0), "desk": time(17, 15)}
REFUND_DAYS = 10  # how long to wait for a refund before asking again
REGIFT_DAYS = 7  # how long before a birthday to get the card out
# Longer than this from purchase is more likely a misread than a real policy.
LONGEST_PLAUSIBLE_WINDOW = 400


@dataclass(frozen=True)
class Deadline:
    on: date | None
    basis: str
    needs_check: bool = False


def work_out_deadline(facts: ReceiptFacts) -> Deadline:
    """Find the last day to return something, and say how we know."""
    found = _printed_date(facts) or _counted_window(facts)

    # Only a holiday extension may move a date later. If two other dates
    # disagree, trusting the later one could cost someone their refund.
    extended = facts.holiday_return_by if _holiday_applies(facts) else None
    if extended and (found is None or extended > found.on):
        found = Deadline(extended, "Holiday extension on the receipt.")

    if found is None:
        return Deadline(None, "No return policy found on this receipt.", needs_check=True)
    return _sanity_check(found, facts)


def _printed_date(facts: ReceiptFacts) -> Deadline | None:
    if not facts.return_by:
        return None
    return Deadline(facts.return_by, "The receipt prints this date.")


def _counted_window(facts: ReceiptFacts) -> Deadline | None:
    days = facts.return_window_days
    if days is None or days < 0:
        return None
    if facts.window_starts == "delivery" and facts.delivered_on:
        return Deadline(
            facts.delivered_on + timedelta(days=days),
            f"{days} days from delivery on {facts.delivered_on:%b %-d}.",
        )
    if not facts.purchased_on:
        return None
    basis = f"{days} days from purchase on {facts.purchased_on:%b %-d}."
    if facts.window_starts == "delivery":
        basis += " The clock starts at delivery, but no delivery date is shown."
    elif facts.window_starts == "unstated":
        basis += " The receipt doesn't say when the clock starts."
    return Deadline(
        facts.purchased_on + timedelta(days=days),
        basis,
        needs_check=facts.window_starts != "purchase",
    )


def _holiday_applies(facts: ReceiptFacts) -> bool:
    if facts.purchased_on is None or facts.holiday_return_by is None:
        return False
    starts = facts.holiday_from or date.min
    ends = facts.holiday_to or facts.holiday_return_by
    return starts <= facts.purchased_on <= ends


def _sanity_check(found: Deadline, facts: ReceiptFacts) -> Deadline:
    if not facts.purchased_on:
        return found
    gap = (found.on - facts.purchased_on).days
    if gap < 0 or gap > LONGEST_PLAUSIBLE_WINDOW:
        return Deadline(found.on, found.basis + " That looks odd, so check it.", needs_check=True)
    return found


def days_left(on: date | None, today: date) -> int | None:
    return None if on is None else (on - today).days


def nag_due(on: date | None, today: date, last_nag: int | None) -> int | None:
    """Return the reminder threshold that has been reached and not yet used."""
    left = days_left(on, today)
    if left is None or left < 0:
        return None
    reached = [n for n in NAG_DAYS if left <= n]
    if not reached:
        return None
    tightest = min(reached)
    return tightest if last_nag is None or tightest < last_nag else None


def next_alarm(
    deadlines: list[date], now: datetime, tz: ZoneInfo, others: Iterable[date] = ()
) -> datetime | None:
    """The next moment anything needs doing, in UTC. `others` are days to wake on as they are."""
    days = [on - timedelta(days=n) for on in deadlines for n in NAG_DAYS] + list(others)
    times = [datetime.combine(day, time(NAG_HOUR), tzinfo=tz) for day in days]
    upcoming = [t for t in times if t > now]
    return min(upcoming).astimezone(ZoneInfo("UTC")) if upcoming else None


def next_wake(alarm: datetime | None, daily: time, now: datetime) -> tuple[datetime, str]:
    """When he'll next get up, and whether his own alarm or the daily look will do it."""
    look = datetime.combine(now.astimezone(UTC).date(), daily, tzinfo=UTC)
    if look <= now:
        look += timedelta(days=1)
    if alarm and now < alarm <= look:
        return alarm, "alarm"
    return look, "daily"
