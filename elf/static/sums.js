// Money and reminder days. No page or canvas in here, so it can be tested on its own.

export const settled = (g) => g.decision === "keep" || g.decision === "done";

export function price(text) {
  const found = /([$£€])?\s*(\d[\d.,]*)\s*([$£€])?/.exec(text || "");
  const sign = found?.[1] || found?.[3];
  if (!sign) return null;
  const digits = found[2].replace(/[.,]+$/, "");
  const cents = /[.,](\d{2})$/.exec(digits);
  const whole = digits.replace(/[.,]\d{2}$/, "").replace(/[.,]/g, "");
  return { sign, value: Number(whole) + (cents ? Number(cents[1]) / 100 : 0) };
}

export function totals(all) {
  // Add up one currency only: the one most gifts are priced in.
  const priced = all.map((g) => [g, price(g.price)]).filter(([, p]) => p);
  const signs = priced.map(([, p]) => p.sign);
  const sign = [...signs].sort((a, b) => signs.filter((s) => s === b).length - signs.filter((s) => s === a).length)[0] || "$";
  const sum = (test) => priced.filter(([g, p]) => p.sign === sign && test(g)).reduce((n, [, p]) => n + p.value, 0);
  const late = (g) => g.days_left < 0;
  return {
    sign,
    risk: sum((g) => !settled(g) && !late(g)),
    lost: sum((g) => !settled(g) && late(g)),
    back: sum((g) => g.decision === "done"),
  };
}

export const cash = (sign, value) => `${sign}${value.toFixed(value % 1 ? 2 : 0)}`;

export function hemText({ sign, risk, lost }) {
  const word = risk ? "SAVE" : lost ? "LOST" : "";
  const sum = `${sign}${Math.round(risk || lost)}`;
  if (!word) return "HO HO HO";
  return word.length + sum.length < 10 ? `${word} ${sum}` : sum;
}

export function eventsOn(gifts, days, nagDays) {
  // What the elf would do a number of days from now, on the reminder days the server uses.
  const found = [];
  for (const g of gifts) {
    if (settled(g) || typeof g.days_left !== "number") continue;
    const left = g.days_left - days;
    if (nagDays.includes(left)) found.push({ kind: "woke", text: `My alarm goes off. I leave a note in Box: “${g.note || g.item}”` });
    if (left === -1) found.push({ kind: "gone", text: `Too late for ${g.item}. ${g.price ? `${g.price} gone.` : "Gone."} A moth moves in.` });
  }
  return found;
}
