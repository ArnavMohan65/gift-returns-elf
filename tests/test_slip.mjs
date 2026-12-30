import assert from "node:assert/strict";
import test from "node:test";
import { answer, tally } from "../elf/static/slip.js";

const people = [
  { name: "Aunt Carol", likes: "bingo", never: { "Aunt Carol": "gave it to you", Susan: "knows Aunt Carol" } },
  { name: "Susan", likes: "gin", never: { Susan: "gave it to you", "Aunt Carol": "knows Susan" } },
  { name: "Raj", likes: "", never: { Raj: "gave it to you" } },
];

test("refuses the giver and their friends every time, and says why", () => {
  for (let n = 0; n < 6; n += 1) {
    assert.equal(answer(people, "Aunt Carol", "Aunt Carol", "fish", n).no, true);
    const friend = answer(people, "Aunt Carol", "Susan", "fish", n);
    assert.equal(friend.no, true);
    assert.match(friend.text, /Susan knows Aunt Carol/);
  }
});

test("lets it go to somebody safe", () => {
  assert.deepEqual(answer(people, "Raj", "Susan", "fish"), {
    no: false, text: "Susan? Likes gin, and doesn't know Raj. Fine. I'll wrap the fish.",
  });
  assert.match(answer(people, "Susan", "Raj", "fish").text, /Likes surprises/);
});

test("counts each refused name once", () => {
  assert.equal(tally(people, "Aunt Carol", new Set(["Raj"])), "");
  assert.match(tally(people, "Aunt Carol", new Set(["Raj", "Susan"])), /so far: 1/);
  assert.match(tally(people, "Aunt Carol", new Set(["Aunt Carol", "Susan"])), /everyone who'd find out/);
});
