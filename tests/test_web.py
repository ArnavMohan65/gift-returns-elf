import json
import re
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from elf import web
from elf.brain import BrainError, TooLong
from elf.gateway import NotConnected
from elf.rounds import WOKEN, make_rounds
from elf.web import Desk, make_handler
from tests.helpers import FakeBox, FakeBrain, a_file, config, new_store


class Web(unittest.TestCase):
    def start(self, mode, brain=None, **limits):
        cfg = config(mode, **({"paid_key": True} | limits))
        store = new_store(cfg)
        make_rounds(cfg, store, FakeBox([a_file("secret-box-id")]), FakeBrain(), lambda *_: True)
        self.rounds_done = threading.Event()

        def make_brain():
            if isinstance(brain, Exception):
                raise brain
            return brain or FakeBrain()

        desk = Desk(cfg, store, make_brain, lambda *_: self.rounds_done.set())
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(desk))
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_port}"
        return store

    def call(self, path, body=None, **headers):
        if body is not None:
            headers = {"X-Elf": "1", "Content-Type": "application/json"} | {
                k.replace("_", "-"): v for k, v in headers.items()
            }
        request = urllib.request.Request(self.base + path, data=body, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=5) as answer:
                return answer.status, json.loads(answer.read())
        except urllib.error.HTTPError as error:
            with error:
                return error.code, json.loads(error.read())

    def test_page_is_always_rechecked_and_locked_down(self):
        self.start("demo")
        with urllib.request.urlopen(self.base + "/app.js", timeout=5) as answer:
            self.assertEqual(answer.headers["Cache-Control"], "no-cache")
            self.assertIn("default-src 'none'", answer.headers["Content-Security-Policy"])

    def test_only_the_public_demo_limits_length(self):
        for mode, longest in (("demo", 6000), ("desk", None)):
            brain = FakeBrain()
            self.start(mode, brain)
            self.call("/api/try", b"receipt", Content_Type="text/plain")
            self.assertEqual(brain.longest, longest)
        self.start("demo", FakeBrain(TooLong("That's much longer than a receipt.")))
        status, answer = self.call("/api/try", b"receipt", Content_Type="text/plain")
        self.assertEqual((status, "longer" in answer["error"]), (413, True))

    def test_every_script_the_page_needs_is_served(self):
        self.start("demo")
        for path in (
            "/",
            "/style.css",
            "/app.js",
            "/knit.js",
            "/scream.js",
            "/slip.js",
            "/sums.js",
            "/wakes.js",
        ):
            with urllib.request.urlopen(self.base + path, timeout=5) as answer:
                self.assertEqual(answer.status, 200, path)

    def test_shared_links_have_a_picture(self):
        self.start("demo")
        with urllib.request.urlopen(self.base + "/", timeout=5) as answer:
            page = answer.read().decode()
        wide, tall = (
            re.search(rf'og:image:{side}" content="(\d+)"', page).group(1).encode()
            for side in ("width", "height")
        )
        path = re.search(r'og:image" content="https://[^/]+(/[^"]+)"', page).group(1)
        with urllib.request.urlopen(self.base + path, timeout=5) as answer:
            picture = answer.read()
            self.assertEqual(answer.headers["Content-Type"], "image/jpeg")
        # A JPEG's size sits just after its SOF0 marker: height, then width.
        frame = picture.index(b"\xff\xc0") + 5
        size = [int.from_bytes(picture[frame + n : frame + n + 2]) for n in (2, 0)]
        self.assertEqual(size, [int(wide), int(tall)])
        self.assertLess(len(picture), 1_000_000)

    def test_page_gets_the_real_reminder_days_and_note_names(self):
        self.start("demo")
        pile = self.call("/api/pile")[1]
        self.assertEqual(pile["nag_days"], [7, 3, 1, 0])
        self.assertEqual(pile["gifts"][0]["note"], "Return by 2026-12-31 - fish.txt")

    def test_game_uses_the_real_rule_and_only_on_the_demo(self):
        text = "Aunt Carol | May 2 | bingo | Susan\nSusan | | |\nRaj | | |"
        self.start("demo").set_meta("people", {"sha1": "x", "text": text})
        carol, susan, raj = self.call("/api/pile")[1]["people"]
        self.assertEqual(
            carol["never"], {"Aunt Carol": "gave it to you", "Susan": "knows Aunt Carol"}
        )
        self.assertEqual(set(susan["never"]), {"Susan", "Aunt Carol"})
        self.assertEqual((list(raj["never"]), raj["on"], raj["days"]), (["Raj"], None, None))
        self.start("desk").set_meta("people", {"sha1": "x", "text": text})
        self.assertNotIn("people", self.call("/api/pile")[1])
        self.assertNotIn("Susan", json.dumps(self.call("/api/pile")[1]))
        self.start("demo")
        self.assertEqual(self.call("/api/pile")[1]["people"], [], "no list yet")

    def test_saved_sample_matches_the_page_and_is_dated_afresh(self):
        self.start("demo", brain=NotConnected("no"))
        saved = self.call("/api/pile")[1]["saved_sample"]
        page = (Path(web.__file__).parent / "static/app.js").read_text()
        sample = re.search(r"const SAMPLE = `(.*?)`;", page, re.S).group(1)
        for part in (saved["shop"], saved["price"], saved["item"], saved["quote"]):
            self.assertIn(part, sample)
        # Dec 14 and 45 days, counted by the same code as everything else. Today is Dec 28.
        self.assertEqual((saved["return_by"], saved["days_left"]), ("2027-01-28", 31))
        self.assertEqual(saved["read_on"], "2026-12-30")
        self.start("desk")
        self.assertNotIn("saved_sample", self.call("/api/pile")[1])

    def test_wake_ups_are_the_real_ones(self):
        store = self.start("demo")
        self.assertEqual(self.call("/api/pile")[1]["wakes"]["latest"], [], "a visit isn't one")
        lines = [
            ("2026-12-28T09:00:02+00:00", "woke", WOKEN["alarm"]),
            ("2026-12-28T09:00:17+00:00", "trouble", "Box answered 500."),
            ("2026-12-28T17:00:02+00:00", "woke", WOKEN["daily"]),
            ("2026-12-28T17:00:10+00:00", "nudge", "Left a reminder."),
            ("2026-12-28T17:00:10+00:00", "elf", "Jingle."),
            ("2026-12-28T19:00:00+00:00", "quiet", "Started by hand."),
        ]
        with store._db() as db:
            db.executemany("INSERT INTO diary (at, kind, text) VALUES (?, ?, ?)", lines)
        wakes = self.call("/api/pile")[1]["wakes"]
        self.assertEqual(wakes["counts"], {"alarm": 1, "daily": 1})
        self.assertEqual([w["by"] for w in wakes["latest"]], ["daily", "alarm"])
        did = [[d["text"] for d in w["did"]] for w in wakes["latest"]]
        self.assertEqual(did, [["Left a reminder."], ["Box answered 500."]])
        self.assertEqual(wakes["next"], {"at": "2026-12-28T17:00:00+00:00", "by": "daily"})

    def test_health_names_the_version(self):
        self.start("demo")
        self.assertEqual(self.call("/healthz"), (200, {"ok": True, "version": "local"}))

    def test_pile_shows_the_gift_but_not_its_box_id(self):
        self.start("demo")
        status, pile = self.call("/api/pile")
        self.assertEqual((status, pile["gifts"][0]["days_left"]), (200, 3))
        self.assertNotIn("secret-box-id", json.dumps(pile))

    def test_demo_visitors_cannot_change_anything(self):
        store = self.start("demo")
        gift = self.call("/api/pile")[1]["gifts"][0]["id"]
        body = json.dumps({"id": gift, "decision": "keep"}).encode()
        self.assertEqual(self.call("/api/decide", body)[0], 403)
        self.assertEqual(self.call("/api/rounds", b"{}")[0], 403)
        self.assertEqual(store.gifts()[0].decision, "undecided")

    def test_owner_can_decide_and_start_rounds(self):
        store = self.start("desk")
        gift = self.call("/api/pile")[1]["gifts"][0]["id"]
        body = json.dumps({"id": gift, "decision": "return"}).encode()
        self.assertEqual(self.call("/api/decide", body)[0], 200)
        self.assertEqual(store.gifts()[0].decision, "return")
        self.assertEqual(self.call("/api/rounds", b"{}")[0], 200)
        self.assertTrue(self.rounds_done.wait(3))

    def test_bad_input(self):
        self.start("desk")
        for body, expected in (
            (b"not json", 400),
            (b"[]", 400),
            (b'{"id":"x","decision":"burn"}', 400),
            (b'{"id":"x","decision":"keep"}', 404),
        ):
            self.assertEqual(self.call("/api/decide", body)[0], expected)
        self.assertEqual(self.call("/api/nope", b"{}")[0], 404)
        self.assertEqual(self.call("/../elf/config.py")[0], 404)

    def test_other_sites_cannot_post(self):
        self.start("desk")
        self.assertEqual(self.call("/api/rounds", b"{}", X_Elf="no")[0], 403)

    def test_try_reads_without_storing(self):
        store = self.start("demo")
        status, found = self.call("/api/try", b"FISH", Content_Type="text/plain; charset=utf-8")
        self.assertEqual((status, found["return_by"]), (200, "2026-12-31"))
        self.assertEqual(len(store.gifts()), 1)

    def test_free_key_never_reads_for_the_public(self):
        self.start("demo", paid_key=False)
        self.assertFalse(self.call("/api/pile")[1]["can_try"])
        self.assertEqual(self.call("/api/try", b"FISH", Content_Type="text/plain")[0], 403)
        self.start("desk", paid_key=False)
        self.assertTrue(self.call("/api/pile")[1]["can_try"])
        self.assertEqual(self.call("/api/try", b"FISH", Content_Type="text/plain")[0], 200)

    def test_try_limits_per_visitor_and_per_day(self):
        self.start("demo", try_it_daily_limit=3, try_it_visitor_limit=2)

        def go(who):
            return self.call("/api/try", b"FISH", Content_Type="text/plain", Fly_Client_IP=who)[0]

        self.assertEqual([go("a"), go("a"), go("a")], [200, 200, 429])
        self.assertEqual([go("b"), go("c")], [200, 429])

    def test_try_refuses_odd_empty_and_huge_files(self):
        self.start("demo")
        self.assertEqual(self.call("/api/try", b"x", Content_Type="text/html")[0], 415)
        self.assertEqual(self.call("/api/try", b" ", Content_Type="text/plain")[0], 400)
        huge = self.call("/api/try", b"", Content_Type="text/plain", Content_Length="99999999")
        self.assertEqual(huge[0], 413)

    def test_try_when_gemini_is_missing_or_failing(self):
        self.start("demo", brain=NotConnected("no"))
        self.assertEqual(self.call("/api/try", b"x", Content_Type="text/plain")[0], 503)
        self.start("demo", brain=FakeBrain(BrainError("boom detail")))
        status, answer = self.call("/api/try", b"x", Content_Type="text/plain")
        self.assertEqual(status, 502)
        self.assertNotIn("boom", answer["error"])
