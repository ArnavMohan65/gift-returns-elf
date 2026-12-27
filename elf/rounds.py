"""One round of work: look in Box, read what's new, act, set the alarm, go back to sleep."""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from . import alarm
from .box import Box, BoxError, BoxFile
from .brain import Action, Brain, BrainError, Unreadable
from .config import Config
from .dates import days_left, nag_due, next_alarm, work_out_deadline
from .facts import ReceiptFacts
from .gateway import NotConnected, find
from .store import Gift, Store

log = logging.getLogger("elf")
OPEN = ("undecided", "return")
MAX_READS_PER_ROUND = 15
REMINDERS = "Reminders"


def make_rounds(
    config: Config,
    store: Store,
    box: Box | None = None,
    brain: Brain | None = None,
    set_alarm: Callable[[str, datetime | None, list[str]], bool] = alarm.set_alarm,
) -> bool:
    """Do one round. Returns False if something stopped it short."""
    try:
        box = box or Box(find("box").base_url)
        brain = brain or Brain(find("gemini"), config.model)
    except NotConnected as error:
        store.write_diary("trouble", f"I can't start my rounds. {error}.")
        return False

    try:
        fresh = _look_in_box(config, store, box, brain)
        acted = _act(config, store, box, brain)
    except (BoxError, BrainError) as error:
        store.write_diary("trouble", f"I had to stop early. {error}.")
        return False
    finally:
        _set_own_alarm(config, store, set_alarm)

    store.set_meta("last_round", config.now().isoformat(timespec="seconds"))
    if not fresh and not acted:
        store.write_diary("quiet", "Checked the Box folder. Nothing new, nobody due a nudge.")
    return True


def _look_in_box(config: Config, store: Store, box: Box, brain: Brain) -> int:
    folder = box.folder_id(config.box_folder)
    if folder is None:
        folder = box.make_folder(config.box_folder)
        store.write_diary("box", f"Made a Box folder called “{config.box_folder}”.")
    files = box.files(folder)

    for name in store.forget_missing({f.id for f in files}):
        store.write_diary("box", f"{name} left the Box folder, so I let it go.")

    known = {g.id: g.sha1 for g in store.gifts()}
    fresh = [f for f in files if known.get(f.id) != f.sha1][:MAX_READS_PER_ROUND]
    for file in fresh:
        _read_one(store, box, brain, file)
    return len(fresh)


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
    gifts = {g.id: g for g in store.gifts() if g.facts and g.decision in OPEN}
    due = {g.id: nag_due(g.deadline, today, g.last_nag) for g in gifts.values()}
    pile = [_describe(g, due[g.id], today) for g in gifts.values()]
    wanted = [p for p in pile if p["needs_draft"] or p["reminder_due"] or p["needs_question"]]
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
        "needs_draft": gift.draft_body is None and (left is None or left >= 0),
        "reminder_due": reminder is not None,
        "needs_question": gift.needs_check and gift.question is None,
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
    if action.kind == "ask" and rules["needs_question"]:
        rules["needs_question"] = False
        return store.save_question(gift.id, text[:300])
    if action.kind == "remind" and rules["reminder_due"]:
        rules["reminder_due"] = False
        _remind(config, box, store.gift(gift.id), text[:300])
        store.save_nag(gift.id, due[gift.id])
        store.write_diary("nudge", f"Left a reminder in Box: {text[:200]}")
        return True
    return False


def _remind(config: Config, box: Box, gift: Gift, message: str) -> None:
    """Leave a note in Box whose name alone says what to do and by when."""
    home = box.folder_id(config.box_folder) or box.make_folder(config.box_folder)
    folder = box.folder_id(REMINDERS, home) or box.make_folder(REMINDERS, home)
    name = f"Return by {gift.deadline:%Y-%m-%d} - {gift.file_name.removesuffix('.txt')[:180]}.txt"
    lines = [message, "", f"Last day to return it: {gift.deadline:%B %-d, %Y}", gift.basis]
    if gift.draft_body:
        lines += [
            "",
            "Message for the shop, not sent:",
            "",
            gift.draft_subject,
            "",
            gift.draft_body,
        ]
    box.leave_note(folder, name, "\n".join(lines) + "\n")


def _set_own_alarm(config: Config, store: Store, set_alarm: Callable) -> None:
    deadlines = [g.deadline for g in store.gifts() if g.deadline and g.decision in OPEN]
    when = next_alarm(deadlines, config.now(), config.tz)
    stamp = when.isoformat() if when else None
    if stamp == store.meta("alarm"):
        return
    root = Path(__file__).resolve().parent.parent
    run = f"cd {root} && ELF_DATA={config.data_dir} {sys.executable} -m elf rounds {config.mode}"
    if set_alarm(f"elf-alarm-{config.mode}", when, ["/bin/sh", "-c", run]):
        store.set_meta("alarm", stamp)
        if when:
            local = when.astimezone(config.tz)
            store.write_diary("alarm", f"Set my alarm for {local:%a %b %-d, %H:%M}.")
    else:
        store.write_diary("trouble", "Couldn't set my alarm clock.")
