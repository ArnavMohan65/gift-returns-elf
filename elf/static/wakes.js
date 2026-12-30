// Words for the log of real wake-ups. The records come from his diary on the Sprite.

const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

export function countdown(ms) {
  if (ms <= 0) return "";
  const seconds = Math.floor(ms / 1000);
  const [d, h, m, s] = [Math.floor(seconds / 86400), Math.floor(seconds / 3600) % 24, Math.floor(seconds / 60) % 60, seconds % 60];
  const parts = d ? [plural(d, "day"), `${h} h`, `${m} min`] : h ? [`${h} h`, `${m} min`, `${s} s`] : [`${m} min`, `${s} s`];
  return parts.join(" ");
}

export function count({ alarm, daily }) {
  if (!alarm && !daily) return "Not yet. My first alarm is still to come.";
  const why = [
    alarm && `${alarm} because my own alarm went off`,
    daily && `${daily} for my daily look`,
  ].filter(Boolean).join(", ");
  return `${plural(alarm + daily, "time")} so far: ${why}. Nobody pressed a button.`;
}

export function outcome(did) {
  if (!did.length) return { text: "I didn't write down what came next.", bad: true };
  return { text: did.map((d) => d.text).join(" "), bad: did.some((d) => d.kind === "trouble") };
}
