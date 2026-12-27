"""Finding a new home for a gift, and the one rule that must never break:
it can't go back to whoever gave it, or to anyone who would tell them.

Plain code only. Gemini picks from the names left over and never sees the others.
"""

from __future__ import annotations

import re
from calendar import isleap
from dataclasses import dataclass
from datetime import date, datetime

PEOPLE_FILE = "People.txt"
TEMPLATE = """# People I can regift to. One person on each line, in this order:
#   name | birthday | what they like | who they know
#
# Nobody gets back a present they gave, or one from somebody they know.
# Say who gave you a present by ending its file name with "from Aunt Carol".
#
# Aunt Carol | May 2 | bingo, singing along | Susan, Grandpa Joe
"""
BIRTHDAYS = ("%b %d", "%B %d", "%d %b", "%d %B", "%Y-%m-%d")


@dataclass(frozen=True)
class Person:
    name: str
    birthday: tuple[int, int] | None
    likes: str
    knows: tuple[str, ...]


def parse_people(text: str) -> tuple[list[Person], list[str]]:
    """Read the owner's list. Also returns anything they should fix."""
    people, problems = [], []
    for number, line in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        name, born, likes, knows, *_ = [part.strip() for part in line.split("|")] + [""] * 4
        if not _words(name):
            problems.append(f"line {number} has no name")
            continue
        birthday = _birthday(born)
        if born and birthday is None:
            problems.append(f"I can't read {name}'s birthday, “{born[:30]}”")
        people.append(Person(name[:60], birthday, likes[:200], tuple(split_names(knows))))
    for person in people:
        for friend in person.knows:
            # A misspelt name here could let a present find its way home.
            if not same_person(friend, people):
                problems.append(f"{person.name} knows {friend[:60]}, who has no line of their own")
    return people, problems


def split_names(text: str) -> list[str]:
    return [n for n in re.split(r"\s*(?:,|;|&|\+|\band\b)\s*", text, flags=re.I) if _words(n)]


def same_person(name: str, people: list[Person]) -> list[Person]:
    """Everyone this name might mean. “Carol” matches “Aunt Carol”, and any other Carol."""
    wanted = _words(name)
    return [p for p in people if wanted and (wanted <= _words(p.name) or _words(p.name) <= wanted)]


def who_gave(file_name: str, given_by: str | None, shop: str | None) -> str | None:
    """The giver as written: the owner's file name first, then the receipt or gift tag."""
    stem = re.sub(r"[-_\s]+", " ", file_name.rsplit(".", 1)[0])
    named = re.search(r"\bfrom (.+)$", stem, flags=re.I)
    # “receipt from Bass & Co” names the shop, not a person.
    if named and not (_words(named.group(1)) & _words(shop or "")):
        return named.group(1)
    return given_by if given_by and _words(given_by) else None


def find_givers(written: str | None, people: list[Person]) -> list[Person] | None:
    """The people a giver's name means, or None if any part of it isn't on the list."""
    found = [same_person(part, people) for part in split_names(written or "")]
    if not found or not all(found):
        return None
    return [person for group in found for person in group]


def off_limits(givers: list[Person], people: list[Person]) -> dict[str, str]:
    """Names that must not get the gift, each with the reason."""
    never = {giver.name: "gave it to you" for giver in givers}
    for giver in givers:
        friends = [p for name in giver.knows for p in same_person(name, people)]
        friends += [p for p in people if any(giver in same_person(n, people) for n in p.knows)]
        for friend in friends:
            never.setdefault(friend.name, f"knows {giver.name}")
    return never


def next_birthday(birthday: tuple[int, int] | None, after: date) -> date | None:
    """The first birthday later than a day."""
    if birthday is None:
        return None
    month, day = birthday
    for year in (after.year, after.year + 1):
        leapless = (month, day) == (2, 29) and not isleap(year)
        found = date(year, month, 28 if leapless else day)
        if found > after:
            return found
    raise AssertionError("a year always has a birthday in it")


def _birthday(text: str) -> tuple[int, int] | None:
    for form in BIRTHDAYS:
        try:
            # A leap year, so that Feb 29 is allowed.
            whole = (text, form) if "%Y" in form else (f"{text} 2024", f"{form} %Y")
            found = datetime.strptime(*whole)
        except ValueError:
            continue
        return found.month, found.day
    return None


def _words(name: str) -> set[str]:
    return set(re.findall(r"\w+", name.casefold()))
