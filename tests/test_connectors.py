"""Real HTTP against a stand-in gateway, and sprite-env replaced by a script."""

import json
import os
import tempfile
import threading
import unittest
from datetime import UTC, datetime
from email import message_from_bytes
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from elf import alarm, gateway
from elf.box import Box, BoxError, BoxFile
from elf.brain import Brain, BrainError, Plan, TooLong, Unreadable, as_content, simple_schema
from elf.facts import ReceiptFacts, quote_is_real
from elf.gateway import Connector, NotConnected
from tests.helpers import QUOTE, facts


class Gateway:
    def __init__(self, answer):
        self.seen = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def handle_any(self):
                size = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(size)
                outer.seen.append((self.command, self.path, dict(self.headers), body))
                status, value = answer(self.command, self.path)
                data = value if isinstance(value, bytes) else json.dumps(value).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = handle_any

            def log_message(self, *_):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def __enter__(self):
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()
        return self

    def __exit__(self, *_):
        self.server.shutdown()
        self.server.server_close()


def reply(text, ended="STOP"):
    content = {"role": "model", "parts": [{"text": text}]}
    return {"candidates": [{"content": content, "finishReason": ended}]}


class BoxCalls(unittest.TestCase):
    def test_pages_through_folders_without_sending_credentials(self):
        entries = [
            {"type": "folder", "id": "9", "name": "Returns Elf"},
            {"type": "file", "id": "1", "name": "a.txt", "sha1": "s", "size": 3},
        ]

        def answer(method, path):
            offset = int(path.split("offset=")[1])
            return 200, {"entries": entries[offset : offset + 1], "total_count": 2}

        with Gateway(answer) as gate:
            box = Box(gate.url)
            self.assertEqual([f.name for f in box.files("0")], ["a.txt"])
            self.assertEqual(box.folder_id("Returns Elf"), "9")
        self.assertTrue(all("Authorization" not in headers for _, _, headers, _ in gate.seen))

    def test_note_is_uploaded_then_replaced(self):
        name = 'Return by 2026-12-31 - "goose"\r\n.txt'
        there = []

        def answer(method, path):
            if method == "GET":
                return 200, {"entries": there, "total_count": len(there)}
            return 201, {}

        with Gateway(answer) as gate:
            box = Box(gate.url)
            box.leave_note("7", name, "Honk ❄")
            there.append({"type": "file", "id": "55", "name": name})
            box.leave_note("7", name, "Honk again")
        first, second = [seen for seen in gate.seen if seen[0] == "POST"]
        self.assertEqual(first[1], "/upload/files/content")
        self.assertEqual(second[1], "/upload/files/55/content")
        parts = self.parts(first)
        self.assertEqual(json.loads(parts[0]), {"name": name, "parent": {"id": "7"}})
        self.assertEqual(parts[1].decode(), "Honk ❄")

    def parts(self, seen):
        head = f"Content-Type: {seen[2]['Content-Type']}\r\n\r\n".encode()
        form = message_from_bytes(head + seen[3])
        return [part.get_payload(decode=True) for part in form.get_payload()]

    def test_refused_note_is_an_error(self):
        def answer(method, path):
            return (200, {"entries": [], "total_count": 0}) if method == "GET" else (403, {})

        with Gateway(answer) as gate, self.assertRaises(BoxError):
            Box(gate.url).leave_note("7", "a.txt", "x")

    @mock.patch("elf.box.time.sleep")
    def test_denied_and_unreachable(self, sleep):
        with Gateway(lambda *_: (403, {})) as gate, self.assertRaises(BoxError) as caught:
            Box(gate.url).files("0")
        self.assertEqual(caught.exception.status, 403)
        with self.assertRaises(BoxError):
            Box("http://127.0.0.1:1").files("0")

    @mock.patch("elf.box.time.sleep")
    def test_a_stumble_is_retried_but_a_refusal_is_not(self, sleep):
        def after(*codes):
            left = list(codes)
            return lambda *_: (left.pop(0) if left else 200, {"entries": [], "total_count": 0})

        with Gateway(after(500, 502)) as gate:
            self.assertEqual(Box(gate.url).files("0"), [])
        self.assertEqual(len(gate.seen), 3)
        for codes, tries in (((500,) * 9, 3), ((403,), 1)):
            with Gateway(after(*codes)) as gate, self.assertRaises(BoxError):
                Box(gate.url).files("0")
            self.assertEqual(len(gate.seen), tries)
        # A save that may have gone through is not sent twice.
        for code, tries in ((500, 1), (503, 3)):
            with Gateway(lambda *_, code=code: (code, {})) as gate, self.assertRaises(BoxError):
                Box(gate.url).make_folder("x")
            self.assertEqual(len(gate.seen), tries)

    def test_big_files_are_not_fetched(self):
        with self.assertRaises(ValueError):
            Box("http://127.0.0.1:1").download(BoxFile("1", "a.pdf", "s", 9 * 1024 * 1024))


class GeminiCalls(unittest.TestCase):
    def setUp(self):
        quick = mock.patch("elf.brain.RETRY_DELAY", 0.01)
        quick.start()
        self.addCleanup(quick.stop)

    def brain(self, gate):
        return Brain(Connector("gemini", gate.url + "/v1/gateway/gemini/c1"), "gemini-helium")

    def test_reads_a_text_receipt_and_checks_the_quote(self):
        with Gateway(lambda *_: (200, reply(facts().model_dump_json()))) as gate:
            found, checked = self.brain(gate).read_receipt("r.txt", f"FISH\n{QUOTE}".encode())
            _, unchecked = self.brain(gate).read_receipt("r.txt", b"FISH, no returns")
            _, picture = self.brain(gate).read_receipt("r.png", b"png")
        self.assertEqual((found.merchant, checked), ("Bass & Co", True))
        self.assertEqual((unchecked, picture), (False, None))
        self.assertEqual(
            gate.seen[0][1],
            "/v1/gateway/gemini/c1/v1beta/models/gemini-helium:generateContent",
        )
        sent = json.loads(gate.seen[0][3])
        self.assertEqual(sent["generationConfig"]["responseMimeType"], "application/json")
        self.assertNotIn("tools", sent)
        image = json.loads(gate.seen[2][3])["contents"][0]["parts"][0]["inlineData"]
        self.assertEqual(image, {"mime_type": "image/png", "data": "cG5n"})

    def test_long_files_are_refused_before_the_paid_reading(self):
        def answer(method, path):
            if path.endswith(":countTokens"):
                return 200, {"totalTokens": 6001}
            return 200, reply(facts().model_dump_json())

        with Gateway(answer) as gate:
            with self.assertRaises(TooLong):
                self.brain(gate).read_receipt("r.pdf", b"%PDF", longest=6000)
            self.assertEqual(len(gate.seen), 1, "only the free count was asked for")
            self.brain(gate).read_receipt("r.pdf", b"%PDF", longest=6001)
        sent = json.loads(gate.seen[-1][3])
        self.assertEqual(sent["generationConfig"]["maxOutputTokens"], 4096)

    def test_no_count_means_no_reading(self):
        for status, body in ((500, {}), (200, {})):
            with Gateway(lambda *_, s=status, b=body: (s, b)) as gate:
                with self.assertRaises(BrainError):
                    self.brain(gate).read_receipt("r.txt", b"FISH", longest=6000)
                self.assertTrue(all(p.endswith(":countTokens") for _, p, _, _ in gate.seen))

    def test_letters_keep_their_paragraphs(self):
        parts = ["Hello,", " ", "May I return it?\n", "[your name]"]
        action = {"kind": "draft", "gift_id": "f1", "subject": "Return", "parts": parts}
        answer = json.dumps({"actions": [action], "diary": "Done."})
        with Gateway(lambda *_: (200, reply(answer))) as gate:
            plan = self.brain(gate).plan_round([{"gift_id": "f1"}])
        self.assertEqual(plan.actions[0].text, "Hello,\n\nMay I return it?\n\n[your name]")

    def test_no_real_key_is_ever_sent(self):
        with (
            mock.patch.dict(os.environ, {"GEMINI_API_KEY": "real", "GOOGLE_API_KEY": "real"}),
            Gateway(lambda *_: (200, reply(facts().model_dump_json()))) as gate,
        ):
            self.brain(gate).read_receipt("r.txt", b"FISH")
        self.assertNotIn("real", gate.seen[0][2].values())

    def test_every_kind_of_failure_becomes_one_kind_of_trouble(self):
        def error(code):
            return code, {"error": {"code": "x", "message": "private detail"}}

        for answer in (
            (200, reply("", "SAFETY")),
            (200, {"promptFeedback": {"blockReason": "OTHER"}}),
            (200, reply('{"is_rec', "MAX_TOKENS")),
            (200, reply("{}")),
            error(400),
            error(403),
            error(429),
            error(500),
        ):
            with (
                self.subTest(answer=answer),
                Gateway(lambda *_, a=answer: a) as gate,
                self.assertRaises(BrainError) as caught,
            ):
                self.brain(gate).read_receipt("r.txt", b"FISH")
            self.assertNotIn("private detail", str(caught.exception))
        with self.assertRaises(BrainError):
            Brain(Connector("gemini", "http://127.0.0.1:1"), "m").read_receipt("r.txt", b"FISH")

    def test_schema_is_flat_and_optional_fields_allow_null(self):
        for shape in (ReceiptFacts, Plan):
            text = json.dumps(simple_schema(shape))
            self.assertNotIn("$ref", text)
            self.assertNotIn("anyOf", text)
        dated = simple_schema(ReceiptFacts)["properties"]["return_by"]
        self.assertEqual((dated["type"], dated["format"]), (["string", "null"], "date"))
        self.assertIn("return_by", simple_schema(ReceiptFacts)["required"])

    def test_unsupported_files(self):
        for name, body in (("a.heic", b"x"), ("a.exe", b"x"), ("noext", b"x"), ("a.txt", b"")):
            with self.assertRaises(Unreadable):
                as_content(name, body)

    def test_quote_matching_ignores_layout_only(self):
        self.assertTrue(quote_is_real(QUOTE, "x RETURN within\n  30 days of purchase"))
        self.assertFalse(quote_is_real("Return within 90 days", QUOTE))
        self.assertFalse(quote_is_real("...", QUOTE))


class SpriteEnv(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="elf-bin-"))
        path = mock.patch.dict(os.environ, {"PATH": f"{self.dir}:/usr/bin:/bin"})
        path.start()
        self.addCleanup(path.stop)

    def script(self, text):
        file = self.dir / "sprite-env"
        file.write_text("#!/bin/sh\n" + text)
        file.chmod(0o755)

    def test_connected(self):
        answer = {
            "match": "connected",
            "connector": {"provider": "box", "gateway_base_url": "http://gate/box/c1/"},
        }
        self.script(f"echo '{json.dumps(answer)}'")
        self.assertEqual(gateway.find("box").base_url, "http://gate/box/c1")

    def test_restricted_and_broken(self):
        self.script("""echo '{"match":"restricted","connector":{"provider":"box"}}'""")
        with self.assertRaisesRegex(NotConnected, "box: restricted"):
            gateway.find("box")
        self.script("exit 3")
        with self.assertRaises(NotConnected):
            gateway.find("box")

    def test_a_different_service_is_not_accepted(self):
        answer = {
            "match": "connected",
            "connector": {"provider": "dropbox", "gateway_base_url": "http://gate/d"},
        }
        self.script(f"echo '{json.dumps(answer)}'")
        with self.assertRaises(NotConnected):
            gateway.find("box")

    def test_alarm_created_then_updated(self):
        log = self.dir / "log"
        when = datetime(2026, 12, 30, 9, 0, tzinfo=UTC)
        self.script(f'echo "$@" >> {log}; [ "$2" = get ] && exit 1; echo "{{}}"')
        self.assertTrue(alarm.set_alarm("elf-alarm-demo", when, ["/bin/true"]))
        self.assertIn("automation create elf-alarm-demo --cron 0 9 30 12 *", log.read_text())
        self.script(f'echo "$@" >> {log}; echo "{{}}"')
        self.assertTrue(alarm.set_alarm("elf-alarm-demo", when, ["/bin/true"]))
        self.assertIn("automation update elf-alarm-demo", log.read_text())
        self.assertTrue(alarm.set_alarm("elf-alarm-demo", None, []))
        self.assertIn("automation pause elf-alarm-demo", log.read_text())
        self.script("exit 1")
        self.assertFalse(alarm.set_alarm("elf-alarm-demo", when, ["/bin/true"]))
