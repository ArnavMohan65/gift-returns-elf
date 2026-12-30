"""The elf's web page. The demo is public and read-only; the desk sits behind Fly's login."""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from collections.abc import Callable
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .brain import Brain, BrainError, TooLong, Unreadable
from .config import Config
from .dates import DAILY_LOOK, NAG_DAYS, REFUND_DAYS, REGIFT_DAYS, days_left, next_wake
from .facts import ReceiptFacts
from .gateway import NotConnected, find
from .regift import next_birthday, off_limits, parse_people
from .rounds import WOKEN, judge, make_rounds, note_name, regift_on
from .store import DECISIONS, Gift, Store

log = logging.getLogger("elf")
STATIC = Path(__file__).parent / "static"
SAMPLE = Path(__file__).parent / "sample.json"  # what Gemini really made of the page's sample
_stamp = Path(__file__).parent.parent / "VERSION"  # written by scripts/install-on-sprite
VERSION = _stamp.read_text().strip() if _stamp.exists() else "local"
PAGES = {
    "/wakes.js": ("wakes.js", "text/javascript; charset=utf-8"),
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/knit.js": ("knit.js", "text/javascript; charset=utf-8"),
    "/scream.js": ("scream.js", "text/javascript; charset=utf-8"),
    "/card.jpg": ("card.jpg", "image/jpeg"),
    "/slip.js": ("slip.js", "text/javascript; charset=utf-8"),
    "/sums.js": ("sums.js", "text/javascript; charset=utf-8"),
}
DEEDS = ("trouble", "nudge", "box", "read", "quiet")
MAX_UPLOAD = 4 * 1024 * 1024
UPLOAD_NAMES = {
    "image/jpeg": "upload.jpg",
    "image/png": "upload.png",
    "image/webp": "upload.webp",
    "application/pdf": "upload.pdf",
    "text/plain": "upload.txt",
}
POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob: data:; "
    "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)


class Refused(Exception):
    def __init__(self, status: HTTPStatus, message: str):
        super().__init__(message)
        self.status = status


class Desk:
    """What the page can ask for, apart from how HTTP carries it."""

    def __init__(
        self,
        config: Config,
        store: Store,
        make_brain: Callable[[], Brain] | None = None,
        rounds: Callable[[Config, Store], bool] = make_rounds,
    ):
        self.config = config
        self.store = store
        self.make_brain = make_brain or (lambda: Brain(find("gemini"), config.model))
        self.rounds = rounds
        self.busy = threading.Lock()
        self.readers = threading.BoundedSemaphore(3)

    def pile(self) -> dict:
        today = self.config.today()
        return {
            "mode": self.config.mode,
            "today": today.isoformat(),
            "paid_key": self.config.paid_key,
            "can_try": self.config.can_try,
            "folder": self.config.box_folder,
            "alarm": self.store.meta("alarm"),
            "nag_days": NAG_DAYS,
            "refund_days": REFUND_DAYS,
            "regift_days": REGIFT_DAYS,
            "last_round": self.store.meta("last_round"),
            "busy": self.busy.locked(),
            "gifts": [self._show(g, today) for g in self.store.gifts()],
            "diary": self.store.diary(),
            "wakes": self._wakes(),
        } | (self._for_visitors(today) if self.config.is_demo else {})

    def _for_visitors(self, today) -> dict:
        return {"people": self._made_up_people(today), "saved_sample": saved_sample(today)}

    def _wakes(self) -> dict:
        """The times an automation really got him up, straight from the diary."""
        counts, latest = self.store.wakes()
        why = {text: name for name, text in WOKEN.items()}
        alarm = self.store.meta("alarm")
        when, by = next_wake(
            datetime.fromisoformat(alarm) if alarm else None,
            DAILY_LOOK[self.config.mode],
            self.config.now(),
        )
        return {
            "counts": {name: counts.get(text, 0) for name, text in WOKEN.items()},
            "latest": [
                {
                    "at": wake["at"],
                    "by": why.get(wake["text"], "daily"),
                    # His musings and plans are in the diary. This is only what he did.
                    "did": [d for d in wake["did"] if d["kind"] in DEEDS],
                }
                for wake in latest
            ],
            "next": {"at": when.isoformat(), "by": by},
        }

    def _made_up_people(self, today) -> list[dict]:
        """The demo's invented list, with who may never get a gift from each of them.

        Never for the desk: those are real people, and the page has no use for them.
        """
        people, _ = parse_people((self.store.meta("people") or {}).get("text", ""))
        shown = []
        for person in people:
            on = next_birthday(person.birthday, today)
            shown.append(
                {
                    "name": person.name,
                    "likes": person.likes,
                    "on": on.isoformat() if on else None,
                    "days": days_left(on, today),
                    "never": off_limits([person], people),
                }
            )
        return shown

    def _show(self, gift: Gift, today) -> dict:
        shown = {
            "id": hashlib.sha256(gift.id.encode()).hexdigest()[:12],
            "file": gift.file_name,
            "problem": gift.problem,
            "decision": gift.decision,
            "draft": {"subject": gift.draft_subject, "body": gift.draft_body}
            if gift.draft_body
            else None,
            "question": gift.question,
        }
        if gift.facts:
            found = (gift.deadline, gift.basis, gift.needs_check)
            shown |= describe(gift.facts, found, today) | {"note": note_name(gift)}
            shown["regift"] = self._show_regift(gift, today)
            if gift.sent_on:
                shown["refund_in"] = REFUND_DAYS - (today - gift.sent_on).days
        return shown

    def _show_regift(self, gift: Gift, today) -> dict | None:
        if not gift.regift or "stuck" in gift.regift:
            return gift.regift
        on = regift_on(gift, today)
        plan = {k: gift.regift[k] for k in ("to", "why", "card", "never")}
        return plan | {"on": on.isoformat() if on else None, "days": days_left(on, today)}

    def decide(self, body: dict) -> dict:
        self._owner_only()
        decision, wanted = body.get("decision"), body.get("id")
        if decision not in DECISIONS:
            raise Refused(
                HTTPStatus.BAD_REQUEST, "Pick keep, return, done, refunded, regift or undecided."
            )
        today = self.config.today()
        for gift in self.store.gifts():
            if self._show(gift, today)["id"] == wanted:
                self.store.decide(gift.id, decision)
                return {"ok": True}
        raise Refused(HTTPStatus.NOT_FOUND, "That gift isn't in the pile.")

    def start_rounds(self) -> dict:
        self._owner_only()
        if not self.busy.acquire(blocking=False):
            raise Refused(HTTPStatus.CONFLICT, "I'm already on my rounds.")
        threading.Thread(target=self._rounds, daemon=True).start()
        return {"ok": True}

    def _rounds(self) -> None:
        try:
            self.rounds(self.config, self.store)
        except Exception:
            log.exception("rounds failed")
            self.store.write_diary("trouble", "I tripped over something. The log has details.")
        finally:
            self.busy.release()

    def try_receipt(self, content_type: str, body: bytes, visitor: str) -> dict:
        """Read a visitor's receipt once and forget it."""
        if not self.config.can_try:
            raise Refused(HTTPStatus.FORBIDDEN, "I'm not reading visitors' receipts just now.")
        name = UPLOAD_NAMES.get(content_type)
        if name is None:
            raise Refused(
                HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "Use a JPEG, PNG, WebP, PDF or plain text."
            )
        if not body.strip():
            raise Refused(HTTPStatus.BAD_REQUEST, "That receipt is empty.")
        try:
            brain = self.make_brain()
        except NotConnected:
            raise Refused(
                HTTPStatus.SERVICE_UNAVAILABLE, "My reading glasses aren't connected yet."
            ) from None
        if not self.readers.acquire(blocking=False):
            raise Refused(HTTPStatus.TOO_MANY_REQUESTS, "Three receipts at once is my limit.")
        try:
            if self.config.is_demo and not self.store.take_try(
                self.config.today(),
                hashlib.sha256(visitor.encode()).hexdigest()[:16],
                self.config.try_it_daily_limit,
                self.config.try_it_visitor_limit,
            ):
                raise Refused(
                    HTTPStatus.TOO_MANY_REQUESTS, "My eyes are tired. Try again tomorrow."
                )
            facts, checked = brain.read_receipt(
                name, body, self.config.try_it_longest if self.config.is_demo else None
            )
        except TooLong as error:
            raise Refused(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, str(error)) from None
        except (BrainError, Unreadable) as error:
            log.warning("try failed: %s", error)
            raise Refused(
                HTTPStatus.BAD_GATEWAY, "I couldn't read that one. Try another?"
            ) from None
        finally:
            self.readers.release()
        if not facts.is_receipt:
            raise Refused(HTTPStatus.UNPROCESSABLE_ENTITY, "That doesn't look like a receipt.")
        return describe(facts, judge(facts, checked), self.config.today())

    def _owner_only(self) -> None:
        if self.config.is_demo:
            raise Refused(HTTPStatus.FORBIDDEN, "The demo pile is look, don't touch.")


def saved_sample(today) -> dict:
    """An earlier reading, for when Gemini can't be asked. The date is still worked out now."""
    saved = json.loads(SAMPLE.read_text())
    facts = ReceiptFacts.model_validate(saved["facts"])
    return describe(facts, judge(facts, True), today) | {"read_on": saved["read_on"]}


def describe(facts: ReceiptFacts, found: tuple, today) -> dict:
    deadline, basis, needs_check = found
    return {
        "item": facts.item,
        "shop": facts.merchant,
        "price": facts.price,
        "motif": facts.motif,
        "return_by": deadline.isoformat() if deadline else None,
        "days_left": days_left(deadline, today),
        "basis": basis,
        "needs_check": needs_check,
        "quote": facts.policy_quote,
        "warranty_months": facts.warranty_months,
    }


def make_handler(desk: Desk) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "Elf"
        sys_version = ""
        timeout = 30

        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if path in PAGES:
                name, kind = PAGES[path]
                self._send(HTTPStatus.OK, (STATIC / name).read_bytes(), kind)
            elif path == "/api/pile":
                self._json(HTTPStatus.OK, desk.pile())
            elif path == "/healthz":
                self._json(HTTPStatus.OK, {"ok": True, "version": VERSION})
            else:
                self._json(HTTPStatus.NOT_FOUND, {"error": "Nothing knitted here."})

        do_HEAD = do_GET

        def do_POST(self) -> None:
            try:
                self._json(HTTPStatus.OK, self._post())
            except Refused as no:
                self._json(no.status, {"error": str(no)})
            except Exception:
                log.exception("request failed")
                self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "I dropped a stitch."})

        def _post(self) -> dict:
            # A header other sites can't add without permission, so they can't post for you.
            if self.headers.get("X-Elf") != "1":
                self.close_connection = True
                raise Refused(HTTPStatus.FORBIDDEN, "Use the page to do that.")
            body = self._body()
            if self.path == "/api/try":
                kind = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                return desk.try_receipt(kind, body, self._visitor())
            if self.path == "/api/decide":
                return desk.decide(_object(body))
            if self.path == "/api/rounds":
                return desk.start_rounds()
            raise Refused(HTTPStatus.NOT_FOUND, "Nothing knitted here.")

        def _body(self) -> bytes:
            length = self.headers.get("Content-Length") or "0"
            if not length.isdigit() or "Transfer-Encoding" in self.headers:
                self.close_connection = True
                raise Refused(HTTPStatus.LENGTH_REQUIRED, "Say how long it is.")
            if int(length) > MAX_UPLOAD:
                self.close_connection = True
                raise Refused(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Keep it under 4 MB.")
            return self.rfile.read(int(length))

        def _visitor(self) -> str:
            # A client can fake this, which is why the daily limit covers everyone together.
            forwarded = self.headers.get("X-Forwarded-For", "")
            return self.headers.get("Fly-Client-IP") or forwarded or self.client_address[0]

        def _json(self, status: HTTPStatus, value: dict) -> None:
            self._send(status, json.dumps(value).encode(), "application/json", store=False)

        def _send(self, status: HTTPStatus, body: bytes, kind: str, store: bool = True) -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache" if store else "no-store")
            self.send_header("Content-Security-Policy", POLICY)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def log_message(self, form: str, *values: object) -> None:
            log.info("%s %s", self.command, self.path.split("?", 1)[0])

    return Handler


def _object(body: bytes) -> dict:
    try:
        value = json.loads(body)
    except ValueError:
        value = None
    if not isinstance(value, dict):
        raise Refused(HTTPStatus.BAD_REQUEST, "That isn't JSON I understand.")
    return value


def serve(config: Config, store: Store, port: int) -> None:
    server = ThreadingHTTPServer(("0.0.0.0", port), make_handler(Desk(config, store)))  # noqa: S104
    server.daemon_threads = True
    log.info("%s listening on %s", config.mode, port)
    server.serve_forever()
