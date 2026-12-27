import assert from "node:assert/strict";
import test from "node:test";
import { eventsOn, hemText, price, totals } from "../elf/static/sums.js";

const gift = (more) => ({ item: "Fish", price: "$24.00", days_left: 8, decision: "undecided", ...more });

test("reads prices the ways receipts print them", () => {
  for (const [text, sign, value] of [
    ["$24.00", "$", 24], ["$1,299.95", "$", 1299.95], ["$1,299", "$", 1299],
    ["12,50 €", "€", 12.5], ["€1.299,00", "€", 1299], ["£5", "£", 5],
  ]) assert.deepEqual(price(text), { sign, value }, text);
  for (const text of [null, "", "free", "24.00"]) assert.equal(price(text), null);
});

test("sorts money into at risk, lost and sent back", () => {
  const sums = totals([
    gift(), gift({ days_left: -1 }), gift({ decision: "done", days_left: -5 }), gift({ decision: "keep" }),
    gift({ days_left: null }), gift({ price: "£99" }), gift({ price: null }),
  ]);
  assert.deepEqual(sums, { sign: "$", risk: 48, lost: 24, back: 24 });
  assert.deepEqual(totals([]), { sign: "$", risk: 0, lost: 0, back: 0 });
});

test("the hem fits ten letters", () => {
  assert.equal(hemText({ sign: "$", risk: 213.45, lost: 24 }), "SAVE $213");
  assert.equal(hemText({ sign: "$", risk: 0, lost: 24 }), "LOST $24");
  assert.equal(hemText({ sign: "$", risk: 0, lost: 0 }), "HO HO HO");
  assert.equal(hemText({ sign: "$", risk: 123456, lost: 0 }), "$123456");
});

test("pretend days match the real reminder days", () => {
  const kinds = (days, more) => eventsOn([gift(more)], days, [7, 3, 1, 0]).map((e) => e.kind);
  assert.deepEqual([0, 1, 2, 5, 7, 8, 9, 10].map((d) => kinds(d).join()), ["", "woke", "", "woke", "woke", "woke", "gone", ""]);
  assert.deepEqual(kinds(1, { decision: "done" }), []);
  assert.deepEqual(kinds(1, { days_left: null }), []);
});
