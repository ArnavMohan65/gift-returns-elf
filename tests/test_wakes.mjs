import assert from "node:assert/strict";
import test from "node:test";
import { count, countdown, outcome } from "../elf/static/wakes.js";

test("counts down in the units that matter", () => {
  const at = (d, h, m, s) => (((d * 24 + h) * 60 + m) * 60 + s) * 1000;
  assert.equal(countdown(at(1, 18, 12, 4)), "1 day 18 h 12 min");
  assert.equal(countdown(at(0, 3, 0, 9)), "3 h 0 min 9 s");
  assert.equal(countdown(at(0, 0, 2, 5) + 999), "2 min 5 s");
  assert.equal(countdown(0), "");
  assert.equal(countdown(-5), "");
});

test("says how often and why", () => {
  assert.equal(
    count({ alarm: 1, daily: 2 }),
    "3 times so far: 1 because my own alarm went off, 2 for my daily look. Nobody pressed a button.",
  );
  assert.equal(count({ alarm: 1, daily: 0 }), "1 time so far: 1 because my own alarm went off. Nobody pressed a button.");
  assert.match(count({ alarm: 0, daily: 0 }), /Not yet/);
});

test("a failure is shown as one", () => {
  assert.deepEqual(outcome([{ kind: "nudge", text: "A." }, { kind: "box", text: "B." }]), { text: "A. B.", bad: false });
  assert.equal(outcome([{ kind: "trouble", text: "Box answered 500." }]).bad, true);
  assert.equal(outcome([]).bad, true);
});
