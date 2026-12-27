import assert from "node:assert/strict";
import test from "node:test";
import { eventsOn, hemText, price, rehomed, totals } from "../elf/static/sums.js";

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
  assert.deepEqual(sums, { sign: "$", risk: 48, lost: 24, owed: 24, back: 0 });
  assert.deepEqual(totals([]), { sign: "$", risk: 0, lost: 0, owed: 0, back: 0 });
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

test("a card goes out once, a week before the birthday, and only when the gift is going", () => {
  const plan = { to: "Dave", on: "2027-02-01", days: 30, never: { Carol: "gave it to you" } };
  const cards = (more) => Array.from({ length: 40 }, (_, d) => d)
    .filter((d) => eventsOn([gift({ regift: plan, ...more })], d, [], 7).some((e) => e.kind === "gift"));
  assert.deepEqual(cards(), [23]);
  assert.deepEqual(cards({ regift: { ...plan, days: 10 } }), [9], "as soon as the window shuts");
  assert.deepEqual(cards({ decision: "keep" }), []);
  assert.deepEqual(cards({ decision: "regift", days_left: null }), [23]);
  assert.equal(rehomed(gift({ days_left: -1 })), false, "no plan, no new home");
});

test("a missing refund is chased on its day", () => {
  const kinds = (d) => eventsOn([gift({ decision: "done", refund_in: 10 })], d, [7, 3, 1, 0]).length;
  assert.deepEqual([9, 10, 11].map(kinds), [0, 1, 0]);
});
