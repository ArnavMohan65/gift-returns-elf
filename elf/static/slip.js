// What he says when a visitor tries to make him break the one rule.
// The answers themselves come from the server, which runs the same rule as the real elf.

const pick = (lines, n) => lines[n % lines.length];

export function answer(people, giver, to, item, refusals = 0) {
  const from = people.find((p) => p.name === giver);
  const person = people.find((p) => p.name === to);
  const why = from.never[to];
  if (to === giver) {
    return {
      no: true,
      text: pick([
        `${to.toUpperCase()}?! ${to} GAVE it to you! Have you no shame?`,
        `Give it BACK to ${to}? With a bow on? AAAAAH!`,
      ], refusals),
    };
  }
  if (why) {
    return {
      no: true,
      text: `${to.toUpperCase()}?! ${pick([
        `No. ${to} ${why}. It'd be all over town by teatime.`,
        `${to} ${why}! They TALK! About SOCKS! They'd certainly talk about this.`,
        `Nice try. ${to} ${why}. I'd rather eat my own sleeve.`,
      ], refusals)}`,
    };
  }
  return {
    no: false,
    text: `${to}? Likes ${person.likes || "surprises"}, and doesn't know ${giver}. Fine. I'll wrap the ${item}.`,
  };
}

export function tally(people, giver, tried) {
  // Counts each forbidden name once, however often it's pressed.
  const never = Object.keys(people.find((p) => p.name === giver).never);
  const caught = never.filter((name) => tried.has(name)).length;
  if (!caught) return "";
  if (caught < never.length) return `Refused so far: ${caught}. There's at least one more name I won't fall for.`;
  return `That's everyone who'd find out: ${never.join(", ")}. I didn't slip once.`;
}
