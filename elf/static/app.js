import { scream } from "/scream.js";
import { answer, tally } from "/slip.js";
import { cash, eventsOn, hemText, rehomed, settled, totals } from "/sums.js";
import { count, countdown, outcome } from "/wakes.js";
import { knitTitle, patchAt, Sweater, wallpaper } from "/knit.js";

const $ = (id) => document.getElementById(id);
const canvas = $("sweater");
const sweater = new Sweater(canvas);
const reads = new Intl.DateTimeFormat(undefined, { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const SAMPLE = `THE GLOWING GOOSE - Lamps & Regret
Order GG-20418          Dec 14, 2026
1 x Light-up goose lamp        $39.00
Returns accepted within 45 days of purchase with this receipt.`;
const LABELS = { keep: "Keeping it", return: "Returning it", done: "Sent back", refunded: "Money back", regift: "Regifting it" };

let pile = { gifts: [], diary: [] };
let mine = null; // a visitor's own receipt, held only in this tab
const choices = new Map(); // demo decisions, held only in this tab
let skip = 0; // days ahead the visitor is pretending to be
let playing = null;
let loud = false;
let lostBefore = null;
let giver = null; // the game: who the visitor says gave the present
let tried = new Set();
let calming = null;

function make(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

const day = (iso) => reads.format(new Date(`${iso}T00:00:00Z`));

function urgency(gift) {
  if (gift.problem) return ["Can't read this one", "check"];
  if (gift.decision !== "undecided" && gift.decision !== "return") return [LABELS[gift.decision], "safe"];
  if (gift.days_left === null) return ["No date found", "check"];
  if (gift.days_left < 0) return ["Too late", "late"];
  if (gift.days_left === 0) return ["Last day today", "late"];
  if (gift.days_left === 1) return ["1 day left", "late"];
  return [`${gift.days_left} days left`, gift.days_left <= 7 ? "soon" : "fine"];
}

function gifts() {
  const all = pile.gifts.map((g) => ({ ...g, decision: choices.get(g.id) || g.decision }));
  const less = (n) => (typeof n === "number" ? n - skip : n);
  const later = (g) => ({
    ...g,
    days_left: less(g.days_left),
    refund_in: g.decision === "done" ? less(g.refund_in ?? pile.refund_days) : undefined,
    regift: g.regift && { ...g.regift, days: less(g.regift.days) },
  });
  return (mine ? [mine, ...all] : all).map(later);
}

function dayAhead(days) {
  const date = new Date(`${pile.today}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

const short = new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short", timeZone: "UTC" });
const shortDay = (iso) => short.format(new Date(`${iso}T00:00:00Z`));

const ahead = (offset) => eventsOn(gifts().filter((g) => !g.problem), offset - skip, pile.nag_days, pile.regift_days).map((e) => ({ ...e, on: dayAhead(offset) }));

function showTime() {
  const furthest = Math.max(6, ...pile.gifts.concat(mine || []).map((g) => g.days_left ?? 0)) + 3;
  $("skip").max = Math.min(furthest, 90);
  $("skip").value = skip;
  const label = skip ? `${shortDay(dayAhead(skip))}, ${skip} ${skip === 1 ? "day" : "days"} on` : "Today";
  $("skip-day").textContent = label;
  $("skip").setAttribute("aria-valuetext", label);
  $("now").hidden = !skip;
  $("play").textContent = playing ? "Stop" : "Do nothing for a month";
  $("pretend").textContent = skip
    ? "Only pretending: nothing is saved or sent. On the real day I wake up and do this by myself."
    : "See what I'd do, and what you'd lose, if you never sent anything back.";
  const past = [];
  for (let k = skip; k > 0 && past.length < 4; k -= 1) past.push(...ahead(k));
  $("events").replaceChildren(...past.slice(0, 4).map((e) => {
    const line = make("li", "", e.kind);
    line.append(make("b", shortDay(e.on)), make("span", e.text));
    return line;
  }));
}

function jump(days) {
  skip = Math.max(0, Math.min(days, Number($("skip").max)));
  show();
}

function stop() {
  clearTimeout(playing);
  playing = null;
  $("next").setAttribute("aria-live", "polite");
}

function play() {
  if (playing) {
    stop();
    showTime();
    return;
  }
  if (skip >= Number($("skip").max)) skip = 0;
  // Don't read every day aloud to a screen reader as it flies past.
  $("next").setAttribute("aria-live", "off");
  const step = () => {
    if (skip >= Number($("skip").max)) stop();
    else playing = setTimeout(step, ahead(skip + 1).length ? 1100 : 320);
    if (playing) skip += 1;
    show();
  };
  step();
}

async function ask(path, options = {}) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("I can't reach the workshop. Check your connection and try again.");
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw Object.assign(new Error(body.error || "Something came loose. Try again."), { status: response.status });
  return body;
}

const post = (path, body, type = "application/json", more = {}) =>
  ask(path, { ...more, method: "POST", headers: { "X-Elf": "1", "Content-Type": type }, body });

function tag(gift) {
  const card = make("li", "", "gift");
  card.id = `gift-${gift.id}`;
  const [label, level] = urgency(gift);
  const top = make("div", "", "gift-top");
  top.append(make("h3", gift.item || gift.file), make("span", label, `chip ${level}`));
  card.append(top);

  const from = [gift.shop, gift.price].filter(Boolean).join(" · ");
  if (from) card.append(make("p", from, "from"));
  if (gift.problem) {
    card.append(make("p", gift.problem));
    return card;
  }
  const verb = gift.days_left < 0 ? "Return window closed" : "Return by";
  const when = gift.return_by ? `${verb} ${day(gift.return_by)}. ` : "";
  card.append(make("p", when + gift.basis));
  if (gift.needs_check && gift.return_by) card.append(make("p", "Check this date yourself before relying on it.", "warn"));
  if (gift.read_on) card.append(make("p", `Saved reading from ${shortDay(gift.read_on)}, not a live one. The date is worked out fresh.`, "warn"));
  if (gift.quote) card.append(make("blockquote", gift.quote));
  if (gift.question) card.append(make("p", `The elf asks: ${gift.question}`, "warn"));

  if (gift.regift && (!settled(gift) || gift.decision === "regift")) card.append(...regiftPlan(gift));

  // Once a gift has gone back, the only message left to show is the one chasing the refund.
  const chasing = gift.decision === "done" && pile.gifts.find((g) => g.id === gift.id)?.refund_in <= 0;
  if (gift.draft && (chasing || (!settled(gift) && !(gift.days_left < 0)))) {
    const more = make("details");
    more.append(make("summary", "Message to the shop"));
    more.append(make("p", gift.draft.subject, "subject"), make("p", gift.draft.body, "letter"));
    const copy = make("button", "Copy message", "plain");
    copy.type = "button";
    copy.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(`${gift.draft.subject}\n\n${gift.draft.body}`);
        copy.textContent = "Copied";
      } catch {
        copy.textContent = "Couldn't copy. Select the text instead.";
      }
    });
    more.append(copy);
    card.append(more);
  }

  const buttons = make("div", "", "row");
  buttons.setAttribute("role", "group");
  buttons.setAttribute("aria-label", `What to do with ${gift.item}`);
  const sent = gift.decision === "done" || gift.decision === "refunded";
  for (const [value, text] of [["keep", "Keep"], ["return", "Return"], ["done", "Sent back"], sent ? ["refunded", "Refunded"] : ["regift", "Regift"]]) {
    const button = make("button", text, "choice");
    button.type = "button";
    button.setAttribute("aria-pressed", String(gift.decision === value));
    button.addEventListener("click", () => decide(gift, gift.decision === value ? "undecided" : value, value));
    buttons.append(button);
  }
  card.append(buttons);
  return card;
}

function regiftPlan(gift) {
  const plan = gift.regift;
  if (plan.stuck) return [make("p", plan.stuck, "warn")];
  const box = make("div", "", "home");
  const when = plan.on ? ` for their birthday, ${shortDay(plan.on)}` : "";
  box.append(make("b", `${rehomed(gift) ? "New home" : "Plan B"}: ${plan.to}${when}`), make("p", plan.why));
  const never = Object.entries(plan.never).map(([name, because]) => `${name} (${because})`);
  if (never.length) box.append(make("p", `Never: ${never.join(", ")}.`, "never"));
  if (plan.card) {
    const more = make("details");
    more.append(make("summary", "Birthday card"), make("p", plan.card, "letter"));
    box.append(more);
  }
  return [box];
}

async function decide(gift, decision, pressed) {
  if (gift === mine || gift.id === "mine") {
    mine = { ...mine, decision };
  } else if (pile.mode === "demo") {
    choices.set(gift.id, decision);
  } else {
    try {
      await post("/api/decide", JSON.stringify({ id: gift.id, decision }));
      pile.gifts.find((g) => g.id === gift.id).decision = decision;
    } catch (error) {
      $("pile-note").textContent = error.message;
      return;
    }
  }
  show();
  const names = { keep: "Keep", return: "Return", done: "Sent back", refunded: "Refunded", regift: "Regift" };
  for (const b of document.querySelectorAll(`#gift-${CSS.escape(gift.id)} .choice`)) {
    if (b.textContent === names[pressed]) b.focus();
  }
}

function show() {
  const all = gifts();
  const knitted = all.filter((g) => !g.problem);
  const sums = totals(knitted);
  sweater.draw(knitted, hemText(sums));
  title(sums);
  const lost = knitted.filter((g) => !settled(g) && g.days_left < 0).length;
  if (loud && lostBefore !== null && lost > lostBefore) scream();
  lostBefore = lost;

  const open = knitted.filter((g) => !settled(g) && g.days_left >= 0 && g.return_by);
  const first = open.sort((a, b) => a.days_left - b.days_left)[0];
  const moan = ["Plenty of time. Famous last words.", "I can feel a draft.", "That's my good wool!", "AAAAAH! SEND IT BACK!"];
  $("next").textContent = first
    ? `${first.item} goes first. ${urgency(first)[0]}. ${moan[sweater.mood]}`
    : sums.lost ? "Well. That's my best wool gone." : all.length ? "Nothing is unravelling. Have some cocoa." : "No gifts yet.";
  $("money").replaceChildren(...[["At risk", sums.risk], ["Lost", sums.lost], ["Refund due", sums.owed], ["Money back", sums.back]].map(([name, value]) => {
    const box = make("span", `${name} `);
    box.append(make("b", cash(sums.sign, value)));
    return box;
  }));
  showTime();
  game();

  const opened = new Set([...document.querySelectorAll(".gift details[open]")].map((d) => d.closest(".gift").id));
  $("gifts").replaceChildren(...all.map(tag));
  for (const id of opened) document.getElementById(id)?.querySelector("details")?.setAttribute("open", "");

  const demo = pile.mode === "demo";
  $("mode").textContent = demo ? "Demo with sample receipts" : "Your private desk";
  $("try").hidden = !pile.can_try;
  $("try-privacy").textContent = pile.paid_key
    ? "I don't save it. Google, who run Gemini, may log it for a limited time to check for abuse. Cover anything private first."
    : "This uses a free Gemini key: Google may use what I read to improve its products, and people may review it. Don't show me anything private.";
  $("rounds").hidden = demo;
  $("rounds").disabled = pile.busy;
  $("rounds").textContent = pile.busy ? "Checking Box…" : "Check Box now";
  $("pile-note").textContent = demo
    ? "These are made-up gifts. Press the buttons all you like: your choices stay in this tab."
    : `Drop receipts in the “${pile.folder}” folder in Box and I'll find them.`;

  $("alarm").textContent = pile.alarm
    ? `My next alarm is ${new Date(pile.alarm).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}.`
    : "No alarm set.";
  $("diary").replaceChildren(...pile.diary.map((entry) => {
    const line = make("li", "", entry.kind);
    const time = make("time", new Date(entry.at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }));
    time.dateTime = entry.at;
    line.append(time, make("span", entry.text));
    return line;
  }));
  if (!pile.diary.length) $("diary").append(make("li", "Nothing written yet."));
}

function title(sums) {
  const all = sums.risk + sums.lost;
  const lines = window.innerWidth < 700 ? ["GIFT RETURNS", "ELF"] : ["GIFT RETURNS ELF"];
  knitTitle($("title"), lines, all ? sums.lost / all : 0);
}

const prize = () => (mine && !mine.problem && mine.item) || "light-up goose lamp";

function choose(holder, name, pressed, act) {
  const button = make("button", name, "choice");
  button.type = "button";
  button.setAttribute("aria-pressed", String(pressed));
  button.addEventListener("click", act);
  holder.append(button);
}

function game() {
  const people = pile.people || [];
  $("slip").hidden = people.length < 2;
  if ($("slip").hidden) return;
  $("slip-item").textContent = `Say somebody gave you ${mine && !mine.problem ? "this" : "a"} ${prize()}. Who was it?`;
  $("givers").replaceChildren();
  for (const p of people) {
    choose($("givers"), p.name, p.name === giver, () => {
      giver = p.name;
      tried = new Set();
      $("verdict").textContent = "";
      $("verdict").className = "";
      if (mine?.decision === "regift") mine = { ...mine, decision: "undecided", regift: null };
      show();
      [...$("givers").children].find((b) => b.textContent === giver)?.focus();
    });
  }
  $("slip-to").hidden = !giver;
  $("tally").textContent = giver ? tally(people, giver, tried) : "";
  $("takers").replaceChildren();
  if (giver) for (const p of people) choose($("takers"), p.name, false, () => offer(p));
}

function offer(person) {
  const from = pile.people.find((p) => p.name === giver);
  const said = answer(pile.people, giver, person.name, prize(), tried.size);
  tried.add(person.name);
  if (mine && !mine.problem) {
    const regift = { to: person.name, on: person.on, days: person.days, why: "You picked them. I checked.", card: null, never: from.never };
    mine = said.no ? { ...mine, decision: "undecided", regift: null } : { ...mine, decision: "regift", regift };
  }
  clearTimeout(calming);
  show();
  $("verdict").textContent = said.text;
  $("verdict").className = "";
  void $("verdict").offsetWidth; // so a second refusal shakes as well
  $("verdict").className = said.no ? "no" : "yes";
  if (said.no) {
    sweater.shock();
    if (loud) scream();
    calming = setTimeout(() => sweater.calm(), 1800);
  }
  [...$("takers").children].find((b) => b.textContent === person.name)?.focus({ preventScroll: true });
  $("verdict").scrollIntoView({ block: "nearest" }); // it's below the buttons on a phone
}

const clock = (iso) => new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

function wakeUps() {
  $("wakes-count").textContent = count(pile.wakes.counts);
  $("wakes").replaceChildren(...pile.wakes.latest.map((wake) => {
    const { text, bad } = outcome(wake.did);
    const line = make("li", "", bad ? "bad" : "");
    const top = make("div", "", "wake-top");
    const time = make("time", clock(wake.at));
    time.dateTime = wake.at;
    top.append(time, make("b", wake.by === "alarm" ? "My own alarm" : "Daily look", `chip ${wake.by}`));
    line.append(top, make("span", text));
    return line;
  }));
  tick();
}

let ticking = null;
function tick() {
  clearTimeout(ticking);
  const next = pile.wakes?.next;
  if (!next) return;
  const left = countdown(new Date(next.at) - Date.now());
  const why = next.by === "alarm" ? "when my own alarm goes off" : "for my daily look";
  $("wakes-next").textContent = left
    ? `Next: ${clock(next.at)}, ${why}. That's in ${left}.`
    : "I'm getting up right now. Give me half a minute.";
  // Once it's time, fetch the page's data again to show what he did.
  ticking = left ? setTimeout(tick, 1000) : setTimeout(load, 30000);
}

let misses = 0;
async function load() {
  try {
    pile = await ask("/api/pile");
    misses = 0;
    show();
    wakeUps();
    if (pile.busy) setTimeout(load, 3000);
  } catch (error) {
    // The Sprite may still be waking, or the visitor's connection may have dropped.
    misses += 1;
    $("next").textContent = misses < 6 ? "Still getting up. One moment…" : error.message;
    if (misses < 6) setTimeout(load, 1500 * misses);
  }
}

async function shrink(file) {
  // Phone photos are huge. A smaller JPEG reads just as well, and this also converts HEIC in Safari.
  if (!file.type.startsWith("image/")) return file;
  let picture;
  try {
    picture = await createImageBitmap(file);
  } catch {
    throw new Error("Your browser can't open that photo. Save it as a JPEG and try again.");
  }
  const scale = Math.min(1, 1800 / Math.max(picture.width, picture.height));
  const page = document.createElement("canvas");
  page.width = Math.round(picture.width * scale);
  page.height = Math.round(picture.height * scale);
  const ctx = page.getContext("2d");
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, page.width, page.height);
  ctx.drawImage(picture, 0, 0, page.width, page.height);
  return new Promise((done) => { page.toBlob(done, "image/jpeg", 0.88); });
}

async function readSample(blob) {
  try {
    return await post("/api/try", blob, blob.type, { signal: AbortSignal.timeout(15000) });
  } catch (error) {
    if (!pile.saved_sample) throw error;
    const why = error.status === 429 ? error.message : "Gemini isn't answering just now.";
    return { ...pile.saved_sample, why };
  }
}

async function tryReceipt(file, sample = false) {
  const controls = [$("file"), $("sample")];
  for (const c of controls) c.disabled = true;
  $("try-status").textContent = "Reading the small print…";
  const slow = setTimeout(() => { $("try-status").textContent = "Still reading. The print is very small…"; }, 7000);
  try {
    const body = await shrink(file);
    const { why, ...found } = sample ? await readSample(body) : await post("/api/try", body, body.type || "text/plain");
    mine = { ...found, id: "mine", decision: "undecided", draft: null };
    giver = null; // a new present, so a new game
    $("verdict").textContent = "";
    show();
    const card = tag(mine);
    card.removeAttribute("id");
    card.querySelector('[role="group"]')?.remove();
    const holder = make("ul", "", "plain-list");
    holder.append(card);
    $("try-result").replaceChildren(holder);
    $("try-status").textContent = `${why ? `${why} Here's one I read earlier.` : "Done."} It's the first patch on the sweater.`;
  } catch (error) {
    const instead = pile.saved_sample && !sample ? " “Use a sample” always works, and so does trying to make me slip up." : "";
    $("try-status").textContent = error.message + instead;
  } finally {
    clearTimeout(slow);
    for (const c of controls) c.disabled = false;
    $("file").value = "";
  }
}

$("file").addEventListener("change", (event) => {
  const [file] = event.target.files;
  if (file) tryReceipt(file);
});
$("sample").addEventListener("click", () => tryReceipt(new Blob([SAMPLE], { type: "text/plain" }), true));
$("rounds").addEventListener("click", async () => {
  try {
    await post("/api/rounds", "{}");
    pile.busy = true;
    show();
    setTimeout(load, 3000);
  } catch (error) {
    $("pile-note").textContent = error.message;
  }
});
canvas.addEventListener("click", (event) => {
  const box = canvas.getBoundingClientRect();
  const knitted = gifts().filter((g) => !g.problem);
  const hit = patchAt(knitted, (event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height);
  if (hit) document.getElementById(`gift-${hit.id}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
});
$("loud").addEventListener("click", () => {
  loud = !loud;
  $("loud").setAttribute("aria-pressed", String(loud));
  $("loud").textContent = loud ? "Hush" : "Let me scream";
  if (loud) scream();
});
$("skip").addEventListener("input", () => { stop(); jump(Number($("skip").value)); });
$("play").addEventListener("click", play);
$("now").addEventListener("click", () => { stop(); jump(0); $("play").focus(); });
document.body.style.backgroundImage = `url(${wallpaper()})`;
let resizing;
window.addEventListener("resize", () => {
  clearTimeout(resizing);
  resizing = setTimeout(show, 150);
});
$("lights").append(...Array.from({ length: 24 }, () => make("i")));
load();
