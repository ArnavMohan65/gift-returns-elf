"""One round of work: look in Box, read what's new, act, set the alarm, go back to sleep."""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from . import alarm
from .box import Box, BoxError, BoxFile
from .brain import Action, Brain, BrainError, Match, Unreadable
from .config import Config
from .dates import (
    REFUND_DAYS,
    REGIFT_DAYS,
    days_left,
    nag_due,
    next_alarm,
    work_out_deadline,
)
from .facts import ReceiptFacts
from .gateway import NotConnected, find
from .regift import (
    PEOPLE_FILE,
    TEMPLATE,
    Person,
    find_givers,
    next_birthday,
    off_limits,
    parse_people,
    who_gave,
)
from .store import Gift, Store

log = logging.getLogger("elf")
OPEN = ("undecided", "return")
MAX_READS_PER_ROUND = 15
TRY_AGAIN = (10, 30, 120)  # minutes to wait after a round that failed
REMINDERS = "Reminders"
FOLDERS = {
    "keep": "Keep",
    "return": "Return",
    "done": "Sent back",
    "refunded": "Refunded",
    "regift": "Regift",
}
MOVED = {
    "undecided": "Back to dithering, then.",
    "keep": "I'll stop fretting about it.",
    "return": "I'll get the message to the shop ready.",
    "done": f"Off it goes. If the money isn't back in {REFUND_DAYS} days, I'll write again.",
    "refunded": "Money back. Lovely.",
    "regift": "I'll find it a home. Not the one it came from.",
}
WOKEN = {
    "alarm": "My alarm went off, so I got up.",
    "daily": "Time for my daily look in the Box folder.",
}


def make_rounds(
    config: Config,
    store: Store,
    box: Box | None = None,
    brain: Brain | None = None,
    set_alarm: Callable[[str, datetime | None, list[str]], bool] = alarm.set_alarm,
    woken_by: str | None = None,
) -> bool:
    """Do one round. Returns False if something stopped it short."""
    if woken_by:
        store.write_diary("woke", WOKEN[woken_by])
    if woken_by == "daily":
        store.set_meta("stumbles", 0)  # a new day, a new set of tries
    try:
        box = box or Box(find("box").base_url)
        brain = brain or Brain(find("gemini"), config.model)
    except NotConnected as error:
        store.write_diary("trouble", f"I can't start my rounds. {error}.")
        _set_own_alarm(config, store, set_alarm, stumbled=True)
        return False

    stumbled = True
    try:
        fresh = _look_in_box(config, store, box, brain)
        store.start_refund_clocks(config.today())
        acted = _act(config, store, box, brain) + _leave_letters(config, store, box)
        acted += _plan_regifts(store, brain) + _leave_cards(config, store, box)
        stumbled = False
    except (BoxError, BrainError) as error:
        store.write_diary("trouble", f"I had to stop early. {error}.")
        return False
    finally:
        _set_own_alarm(config, store, set_alarm, stumbled)

    store.set_meta("last_round", config.now().isoformat(timespec="seconds"))
    if not fresh and not acted:
        store.write_diary("quiet", "Checked the Box folder. Nothing new, nobody due a nudge.")
    return True


def _look_in_box(config: Config, store: Store, box: Box, brain: Brain) -> int:
    placed = _sorted_by_folder(config, store, box)
    files = [file for group in placed.values() for file in group]

    for name in store.forget_missing({f.id for f in files}):
        store.write_diary("box", f"{name} left the Box folder, so I let it go.")

    names = {g.id: g.file_name for g in store.gifts()}
    for file in files:
        if names.get(file.id, file.name) != file.name:
            store.rename(file.id, file.name)

    known = {g.id: g.sha1 for g in store.gifts()}
    fresh = [f for f in files if known.get(f.id) != f.sha1][:MAX_READS_PER_ROUND]
    for file in fresh:
        _read_one(store, box, brain, file)
    return len(fresh) + _notice_moves(store, placed)


def _sorted_by_folder(config: Config, store: Store, box: Box) -> dict[str, list[BoxFile]]:
    """Receipts by what the owner decided. Loose ones in the main folder are undecided."""
    home = box.folder_id(config.box_folder)
    if home is None:
        home = box.make_folder(config.box_folder)
        store.write_diary("box", f"Made a Box folder called “{config.box_folder}”.")
    loose = box.files(home)
    _read_people(store, box, home, [f for f in loose if f.name == PEOPLE_FILE])
    placed = {"undecided": [f for f in loose if f.name != PEOPLE_FILE]}
    there = box.folders(home)
    for decision, name in FOLDERS.items():
        if name in there:
            placed[decision] = box.files(there[name])
        else:
            box.make_folder(name, home)
    return placed


def _read_people(store: Store, box: Box, home: str, found: list[BoxFile]) -> None:
    """Keep up with the owner's list of people, or leave them a blank one to fill in."""
    if not found:
        box.leave_note(home, PEOPLE_FILE, TEMPLATE)
        return
    if (store.meta("people") or {}).get("sha1") == found[0].sha1:
        return
    text = box.download(found[0]).decode("utf-8", errors="replace")
    people, problems = parse_people(text)
    store.set_meta("people", {"sha1": found[0].sha1, "text": text})
    store.forget_regifts()
    if people:
        count = "1 person" if len(people) == 1 else f"{len(people)} people"
        store.write_diary("box", f"Read {PEOPLE_FILE} from Box: {count} I could regift to.")
    if problems:
        store.write_diary("trouble", f"Please check {PEOPLE_FILE}: {'; '.join(problems[:4])}.")


def _notice_moves(store: Store, placed: dict[str, list[BoxFile]]) -> int:
    """Moving a receipt between folders in Box is how the owner tells the elf what to do."""
    gifts = {g.id: g for g in store.gifts()}
    moved = 0
    for decision, files in placed.items():
        for gift in (gifts[f.id] for f in files if f.id in gifts):
            if gift.place == decision:
                continue
            store.move(gift.id, decision)
            item = gift.facts.item if gift.facts else gift.file_name
            where = FOLDERS.get(decision, "the main folder")
            store.write_diary("box", f"{item} is in {where} in Box now. {MOVED[decision]}")
            moved += 1
    return moved


def _read_one(store: Store, box: Box, brain: Brain, file: BoxFile) -> None:
    try:
        facts, checked = brain.read_receipt(file.name, box.download(file))
    except (Unreadable, ValueError) as error:
        store.save_read(file.id, file.name, file.sha1, None, problem=str(error))
        store.write_diary("box", f"Couldn't read {file.name}: {error}")
        return
    if not facts.is_receipt:
        problem = "This doesn't look like a receipt."
        store.save_read(file.id, file.name, file.sha1, None, problem=problem)
        store.write_diary("box", f"{file.name} doesn't look like a receipt, so I left it alone.")
        return
    found = judge(facts, checked)
    store.save_read(file.id, file.name, file.sha1, facts, None, *found)
    when = f"return by {found[0]:%b %-d}" if found[0] else "but no return date on it"
    store.write_diary("read", f"Read {file.name} from Box: {facts.item}, {when}.")


def judge(facts: ReceiptFacts, quote_checked: bool | None) -> tuple:
    """Deadline, reason and doubt for a fresh reading."""
    found = work_out_deadline(facts)
    doubtful, basis = found.needs_check, found.basis
    if found.on and quote_checked is False:
        doubtful = True
        basis += " I couldn't match the policy wording to the receipt, so check it."
    return found.on, basis, doubtful


def _act(config: Config, store: Store, box: Box, brain: Brain) -> int:
    today = config.today()
    gifts = {g.id: g for g in store.gifts() if g.facts and g.decision in (*OPEN, "done")}
    due = {
        g.id: nag_due(g.deadline, today, g.last_nag) if g.decision in OPEN else None
        for g in gifts.values()
    }
    pile = [_describe(g, due[g.id], today) for g in gifts.values()]
    needs = ("needs_draft", "reminder_due", "needs_question", "needs_chase")
    wanted = [p for p in pile if any(p[need] for need in needs)]
    if not wanted:
        return 0

    plan = brain.plan_round(wanted)
    allowed = {p["gift_id"]: p for p in wanted}
    done = 0
    # Drafts go first, so a reminder can include the message to send.
    for action in sorted(plan.actions, key=lambda a: a.kind != "draft"):
        rules = allowed.get(action.gift_id)
        if rules and _carry_out(config, store, box, gifts[action.gift_id], action, rules, due):
            done += 1
    store.write_diary("elf", plan.diary[:400])
    return done


def _describe(gift: Gift, reminder: int | None, today) -> dict:
    left = days_left(gift.deadline, today)
    facts = gift.facts
    still_open = gift.decision in OPEN
    waited = (today - gift.sent_on).days if gift.sent_on else 0
    return {
        "gift_id": gift.id,
        "item": facts.item,
        "shop": facts.merchant,
        "order_number": facts.order_number,
        "purchased_on": facts.purchased_on.isoformat() if facts.purchased_on else None,
        "return_by": gift.deadline.isoformat() if gift.deadline else None,
        "days_left": left,
        "how_we_know": gift.basis,
        "owner_decision": gift.decision,
        "sent_back_on": gift.sent_on.isoformat() if gift.sent_on else None,
        "needs_draft": still_open and gift.draft_body is None and (left is None or left >= 0),
        "reminder_due": reminder is not None,
        "needs_question": still_open and gift.needs_check and gift.question is None,
        "needs_chase": waited >= REFUND_DAYS and not gift.chased,
    }


def _carry_out(
    config: Config,
    store: Store,
    box: Box,
    gift: Gift,
    action: Action,
    rules: dict,
    due: dict[str, int | None],
) -> bool:
    """Gemini proposes; this decides. Nothing here can send, pay or delete."""
    text = action.text.strip()
    if not text:
        return False
    if action.kind == "draft" and rules["needs_draft"]:
        subject = (action.subject or f"Return request: {gift.facts.item}").strip()
        rules["needs_draft"] = False
        return store.save_draft(gift.id, subject[:150], text[:1500])
    if action.kind == "chase" and rules["needs_chase"]:
        subject = (action.subject or f"Refund not received: {gift.facts.item}").strip()[:150]
        rules["needs_chase"] = False
        note = ["No refund yet. Message for the shop, not sent:", "", subject, "", text[:1500]]
        name = f"Refund overdue - {_plain(gift.file_name)}.txt"
        box.leave_note(_reminders(config, box), name, "\n".join(note) + "\n")
        store.save_chase(gift.id, subject, text[:1500])
        store.write_diary("nudge", f"No refund yet for {gift.facts.item}. I wrote again.")
        return True
    if action.kind == "ask" and rules["needs_question"]:
        rules["needs_question"] = False
        return store.save_question(gift.id, text[:300])
    if action.kind == "remind" and rules["reminder_due"]:
        rules["reminder_due"] = False
        _leave_note(config, box, store.gift(gift.id), text[:300])
        store.save_nag(gift.id, due[gift.id])
        store.write_diary("nudge", f"Left a reminder in Box: {text[:200]}")
        return True
    return False


def _leave_letters(config: Config, store: Store, box: Box) -> int:
    """Put the message to the shop in Box for each gift the owner has decided to return."""
    today, left = config.today(), 0
    for gift in store.gifts():
        late = gift.deadline is not None and gift.deadline < today
        if gift.decision != "return" or not gift.draft_body or gift.noted or late:
            continue
        _leave_note(config, box, gift, f"You're returning this: {gift.facts.item}.")
        store.save_noted(gift.id)
        store.write_diary("box", f"Left the message to the shop in Box for {gift.facts.item}.")
        left += 1
    return left


def note_name(gift: Gift) -> str:
    """A file name that says what to do and by when, without opening it."""
    when = f"Return by {gift.deadline:%Y-%m-%d}" if gift.deadline else "Return, date unknown"
    return f"{when} - {_plain(gift.file_name)}.txt"


def _plain(file_name: str) -> str:
    return file_name.removesuffix(".txt")[:150]


def _reminders(config: Config, box: Box) -> str:
    home = box.folder_id(config.box_folder) or box.make_folder(config.box_folder)
    return box.folder_id(REMINDERS, home) or box.make_folder(REMINDERS, home)


def _leave_note(config: Config, box: Box, gift: Gift, message: str) -> None:
    last_day = f"{gift.deadline:%B %-d, %Y}" if gift.deadline else "not known"
    lines = [message, "", f"Last day to return it: {last_day}", gift.basis]
    if gift.draft_body:
        lines += [
            "",
            "Message for the shop, not sent:",
            "",
            gift.draft_subject,
            "",
            gift.draft_body,
        ]
    box.leave_note(_reminders(config, box), note_name(gift), "\n".join(lines) + "\n")


def _plan_regifts(store: Store, brain: Brain) -> int:
    """Choose who could have each gift instead. Gemini only ever sees who is allowed."""
    people, _ = parse_people((store.meta("people") or {}).get("text", ""))
    if not people:
        return 0
    asking, done = {}, 0
    for gift in store.gifts():
        if not gift.facts or gift.regift or gift.decision not in (*OPEN, "regift"):
            continue
        written = who_gave(gift.file_name, gift.facts.given_by, gift.facts.merchant)
        givers = find_givers(written, people)
        if givers is None:
            store.save_regift(gift.id, {"stuck": _ask_who(written)})
            continue
        never = off_limits(givers, people)
        allowed = [p for p in people if p.name not in never]
        if allowed:
            asking[gift.id] = (gift, givers, never, {p.name: p for p in allowed})
        else:
            why = "Everyone else on your list would find out."
            plan = {"to": "a charity shop", "birthday": None, "why": why, "card": None}
            done += store.save_regift(gift.id, plan | {"never": never})
    if not asking:
        return done
    presents = [
        {
            "gift_id": gift.id,
            "item": gift.facts.item,
            "candidates": [{"name": p.name, "likes": p.likes} for p in allowed.values()],
        }
        for gift, _, _, allowed in asking.values()
    ]
    for match in brain.match_regifts(presents):
        gift, givers, never, allowed = asking.pop(match.gift_id, (None, None, None, {}))
        person = allowed.get(match.person)
        if person is None or _gives_it_away(match, givers):
            continue
        plan = {"to": person.name, "birthday": person.birthday, "why": match.why.strip()[:240]}
        store.save_regift(gift.id, plan | {"card": match.card.strip()[:600], "never": never})
        store.write_diary("regift", f"If {gift.facts.item} misses its window: {person.name}.")
        done += 1
    return done


def _ask_who(written: str | None) -> str:
    if written:
        ask = f"“{written[:60]}” gave you this, but I can't find them in {PEOPLE_FILE}. Add them."
    else:
        ask = "Who gave you this? Add “from …” to the end of its file name."
    return f"{ask} I won't regift it until I'm sure it can't go back to them."


def _gives_it_away(match: Match, givers: list[Person]) -> bool:
    written = f"{match.why} {match.card}".casefold()
    return any(giver.name.casefold() in written for giver in givers)


def regift_on(gift: Gift, today: date) -> date | None:
    """The birthday to aim for: after the return window, unless the owner has already decided."""
    if not gift.regift or not gift.regift.get("birthday"):
        return None
    waiting = gift.decision in OPEN and gift.deadline is not None and gift.deadline >= today
    return next_birthday(tuple(gift.regift["birthday"]), gift.deadline if waiting else today)


def _is_going(gift: Gift, today: date) -> bool:
    """Whether the regift plan is now the real plan, not just the fallback."""
    if not gift.regift or not gift.regift.get("to"):
        return False
    late = gift.deadline is not None and gift.deadline < today
    return gift.decision == "regift" or (gift.decision in OPEN and late)


def _leave_cards(config: Config, store: Store, box: Box) -> int:
    today, left = config.today(), 0
    for gift in store.gifts():
        on = regift_on(gift, today)
        soon = on is None or (on - today).days <= REGIFT_DAYS
        if gift.regift_noted or not _is_going(gift, today) or not soon:
            continue
        plan, item = gift.regift, gift.facts.item
        when = f" for their birthday on {on:%B %-d}" if on else ""
        lines = [f"Give the {item} to {plan['to']}{when}.", plan["why"]]
        lines += ["", "Never to:", *(f"- {name}: {why}" for name, why in plan["never"].items())]
        if plan["card"]:
            lines += ["", "For the card:", "", plan["card"]]
        to = plan["to"].replace("/", "-").replace("\\", "-")
        name = f"Regift to {to}{f' by {on:%Y-%m-%d}' if on else ''} - {_plain(gift.file_name)}.txt"
        box.leave_note(_reminders(config, box), name, "\n".join(lines) + "\n")
        store.save_regift_noted(gift.id)
        store.write_diary("nudge", f"Left the card in Box: {item}, to {plan['to']}{when}.")
        left += 1
    return left


def _other_days(config: Config, store: Store) -> list[date]:
    """Days to wake for refunds and birthdays, and the day after a window shuts."""
    today, days = config.today(), []
    for gift in store.gifts():
        if gift.sent_on and not gift.chased:
            days.append(gift.sent_on + timedelta(days=REFUND_DAYS))
        if not gift.regift or not gift.regift.get("to") or gift.regift_noted:
            continue
        waiting = gift.decision in OPEN and not _is_going(gift, today)
        if waiting and gift.deadline is None:
            continue
        on = regift_on(gift, today)
        first = gift.deadline + timedelta(days=1) if waiting else today
        if gift.decision in (*OPEN, "regift"):
            days.append(max(first, on - timedelta(days=REGIFT_DAYS)) if on else first)
    return days


def _next_try(config: Config, store: Store, stumbled: bool) -> datetime | None:
    """When to try a failed round again. After the last one, the daily look has to do."""
    stumbles = (store.meta("stumbles") or 0) + 1 if stumbled else 0
    store.set_meta("stumbles", stumbles)
    if not 0 < stumbles <= len(TRY_AGAIN):
        return None
    soon = config.now().astimezone(UTC) + timedelta(minutes=TRY_AGAIN[stumbles - 1])
    return soon.replace(second=0, microsecond=0)


def _set_own_alarm(
    config: Config, store: Store, set_alarm: Callable, stumbled: bool = False
) -> None:
    deadlines = [g.deadline for g in store.gifts() if g.deadline and g.decision in OPEN]
    when = next_alarm(deadlines, config.now(), config.tz, _other_days(config, store))
    again = _next_try(config, store, stumbled)
    when = min(filter(None, (when, again)), default=None)
    stamp = when.isoformat() if when else None
    if stamp == store.meta("alarm"):
        return
    root = Path(__file__).resolve().parent.parent
    task = f"-m elf rounds {config.mode} --woken-by alarm"
    run = f"cd {root} && ELF_DATA={config.data_dir} {sys.executable} {task}"
    if set_alarm(f"elf-alarm-{config.mode}", when, ["/bin/sh", "-c", run]):
        store.set_meta("alarm", stamp)
        if when:
            local = when.astimezone(config.tz)
            store.write_diary("alarm", f"Set my alarm for {local:%a %b %-d, %H:%M}.")
    else:
        store.write_diary("trouble", "Couldn't set my alarm clock.")
