"""Real HTTP against a stand-in gateway, and sprite-env replaced by a script."""

import json
import os
import tempfile
import threading
import unittest
from datetime import UTC, date, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

import anthropic

from elf import alarm, gateway
from elf.box import Box, BoxError, BoxFile
from elf.brain import Brain, BrainError, Unreadable, as_content
from elf.facts import quote_is_real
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


def message(text, stop="end_turn"):
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-6",
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop,
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }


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

    def test_task_carries_the_deadline(self):
        with Gateway(lambda *_: (201, {"id": "t"})) as gate:
            Box(gate.url).pin_task("1", "Send it back", date(2026, 12, 31))
        sent = json.loads(gate.seen[0][3])
        self.assertEqual(sent["due_at"], "2026-12-31T23:59:00Z")
        self.assertEqual(sent["item"], {"type": "file", "id": "1"})

    def test_denied_and_unreachable(self):
        with Gateway(lambda *_: (403, {})) as gate, self.assertRaises(BoxError) as caught:
            Box(gate.url).files("0")
        self.assertEqual(caught.exception.status, 403)
        with self.assertRaises(BoxError):
            Box("http://127.0.0.1:1").files("0")

    def test_big_files_are_not_fetched(self):
        with self.assertRaises(ValueError):
            Box("http://127.0.0.1:1").download(BoxFile("1", "a.pdf", "s", 9 * 1024 * 1024))


class ClaudeCalls(unittest.TestCase):
    def brain(self, gate):
        return Brain(Connector("claude", gate.url), "claude-opus-5-6")

    def test_reads_a_text_receipt_and_checks_the_quote(self):
        with Gateway(lambda *_: (200, message(facts().model_dump_json()))) as gate:
            found, checked = self.brain(gate).read_receipt("r.txt", f"FISH\n{QUOTE}".encode())
            _, unchecked = self.brain(gate).read_receipt("r.txt", b"FISH, no returns")
            _, picture = self.brain(gate).read_receipt("r.png", b"png")
        self.assertEqual(
            (found.merchant, checked, unchecked, picture), ("Bass & Co", True, False, None)
        )
        sent = json.loads(gate.seen[0][3])
        self.assertEqual(sent["model"], "claude-opus-5-6")
        self.assertNotIn("tools", sent)

    def test_refusal_bad_shape_and_errors_become_one_kind_of_trouble(self):
        for answer in (
            (200, message("", "refusal")),
            (200, message("{}")),
            (400, {"type": "error", "error": {"type": "invalid_request_error", "message": "x"}}),
        ):
            with Gateway(lambda *_, a=answer: a) as gate, self.assertRaises(BrainError):
                self.brain(gate).read_receipt("r.txt", b"FISH")

    def test_unsupported_files(self):
        for name, body in (("a.heic", b"x"), ("a.exe", b"x"), ("noext", b"x"), ("a.txt", b"")):
            with self.assertRaises(Unreadable):
                as_content(name, body)

    def test_quote_matching_ignores_layout_only(self):
        self.assertTrue(quote_is_real(QUOTE, "x RETURN within\n  30 days of purchase"))
        self.assertFalse(quote_is_real("Return within 90 days", QUOTE))
        self.assertFalse(quote_is_real("...", QUOTE))

    def test_sdk_is_the_real_one(self):
        self.assertTrue(hasattr(anthropic.Anthropic(api_key="x").beta.messages, "parse"))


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
