// Money and reminder days. No page or canvas in here, so it can be tested on its own.

export const settled = (g) => ["keep", "done", "refunded", "regift"].includes(g.decision);

// Going to a new home: the owner chose it, or the window has shut and there's a plan.
export const rehomed = (g) => g.decision === "regift" || (!settled(g) && g.days_left < 0 && Boolean(g.regift?.to));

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
    owed: sum((g) => g.decision === "done"),
    back: sum((g) => g.decision === "refunded"),
  };
}

export const cash = (sign, value) => `${sign}${value.toFixed(value % 1 ? 2 : 0)}`;

export function hemText({ sign, risk, lost }) {
  const word = risk ? "SAVE" : lost ? "LOST" : "";
  const sum = `${sign}${Math.round(risk || lost)}`;
  if (!word) return "HO HO HO";
  return word.length + sum.length < 10 ? `${word} ${sum}` : sum;
}

function cardDue(g, days, regiftDays) {
  if (!g.regift?.to || !rehomed({ ...g, days_left: g.days_left - days })) return false;
  return typeof g.regift.days !== "number" || g.regift.days - days <= regiftDays;
}

export function eventsOn(gifts, days, nagDays, regiftDays = 7) {
  // What the elf would do a number of days from now, on the reminder days the server uses.
  const found = [];
  for (const g of gifts) {
    if (g.decision === "done" && g.refund_in === days) found.push({ kind: "woke", text: `Still no refund for ${g.item}. I leave a firmer message in Box.` });
    if (cardDue(g, days, regiftDays) && !cardDue(g, days - 1, regiftDays)) {
      const party = g.regift.on ? `${g.regift.to}'s birthday is coming. ` : "";
      const never = Object.keys(g.regift.never)[0];
      found.push({ kind: "gift", text: `${party}I leave the card in Box: ${g.item}, to ${g.regift.to}.${never ? ` Not a word to ${never}.` : ""}` });
    }
    if (settled(g) || typeof g.days_left !== "number") continue;
    const left = g.days_left - days;
    if (nagDays.includes(left)) found.push({ kind: "woke", text: `My alarm goes off. I leave a note in Box: “${g.note || g.item}”` });
    if (left === -1) found.push({ kind: "gone", text: `Too late for ${g.item}. ${g.price ? `${g.price} gone.` : "Gone."} ${g.regift?.to ? `Plan B: ${g.regift.to}.` : "A moth moves in."}` });
  }
  return found;
}
