import { draw, layout } from "/knit.js";

const $ = (id) => document.getElementById(id);
const canvas = $("sweater");
const reads = new Intl.DateTimeFormat(undefined, { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const SAMPLE = `THE GLOWING GOOSE - Lamps & Regret
Order GG-20418          Dec 14, 2026
1 x Light-up goose lamp        $39.00
Returns accepted within 45 days of purchase with this receipt.`;
const LABELS = { keep: "Keeping it", return: "Returning it", done: "Sent back" };

let pile = { gifts: [], diary: [] };
let mine = null; // a visitor's own receipt, held only in this tab
const choices = new Map(); // demo decisions, held only in this tab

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
  return mine ? [mine, ...all] : all;
}

async function ask(path, options = {}) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("I can't reach the workshop. Check your connection and try again.");
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error || "Something came loose. Try again.");
  return body;
}

const post = (path, body, type = "application/json") =>
  ask(path, { method: "POST", headers: { "X-Elf": "1", "Content-Type": type }, body });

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
  if (gift.quote) card.append(make("blockquote", gift.quote));
  if (gift.question) card.append(make("p", `The elf asks: ${gift.question}`, "warn"));

  if (gift.draft && gift.decision !== "keep" && gift.decision !== "done" && !(gift.days_left < 0)) {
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
  for (const [value, text] of [["keep", "Keep"], ["return", "Return"], ["done", "Sent back"]]) {
    const button = make("button", text, "choice");
    button.type = "button";
    button.setAttribute("aria-pressed", String(gift.decision === value));
    button.addEventListener("click", () => decide(gift, gift.decision === value ? "undecided" : value, value));
    buttons.append(button);
  }
  card.append(buttons);
  return card;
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
  const names = { keep: "Keep", return: "Return", done: "Sent back" };
  for (const b of document.querySelectorAll(`#gift-${CSS.escape(gift.id)} .choice`)) {
    if (b.textContent === names[pressed]) b.focus();
  }
}

function show() {
  const all = gifts();
  const knitted = all.filter((g) => !g.problem);
  draw(canvas, knitted);

  const open = knitted.filter((g) => ["undecided", "return"].includes(g.decision) && g.days_left >= 0 && g.return_by);
  const first = open.sort((a, b) => a.days_left - b.days_left)[0];
  $("next").textContent = first
    ? `Next to unravel: ${first.item}. ${urgency(first)[0]}.`
    : all.length ? "Nothing is unravelling. Have some cocoa." : "No gifts yet.";

  const opened = new Set([...document.querySelectorAll(".gift details[open]")].map((d) => d.closest(".gift").id));
  $("gifts").replaceChildren(...all.map(tag));
  for (const id of opened) document.getElementById(id)?.querySelector("details")?.setAttribute("open", "");

  const demo = pile.mode === "demo";
  $("mode").textContent = demo ? "Demo with sample receipts" : "Your private desk";
  $("try").hidden = !pile.can_try;
  document.body.classList.toggle("no-try", !pile.can_try);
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

async function load() {
  try {
    pile = await ask("/api/pile");
    show();
    if (pile.busy) setTimeout(load, 3000);
  } catch (error) {
    $("next").textContent = error.message;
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

async function tryReceipt(file) {
  const controls = [$("file"), $("sample")];
  for (const c of controls) c.disabled = true;
  $("try-status").textContent = "Reading the small print…";
  try {
    const body = await shrink(file);
    const found = await post("/api/try", body, body.type || "text/plain");
    mine = { ...found, id: "mine", decision: "undecided", draft: null };
    show();
    const card = tag(mine);
    card.removeAttribute("id");
    card.querySelector('[role="group"]')?.remove();
    const holder = make("ul", "", "plain-list");
    holder.append(card);
    $("try-result").replaceChildren(holder);
    $("try-status").textContent = "Done. It's the first patch on the sweater.";
  } catch (error) {
    $("try-status").textContent = error.message;
  } finally {
    for (const c of controls) c.disabled = false;
    $("file").value = "";
  }
}

$("file").addEventListener("change", (event) => {
  const [file] = event.target.files;
  if (file) tryReceipt(file);
});
$("sample").addEventListener("click", () => tryReceipt(new Blob([SAMPLE], { type: "text/plain" })));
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
  const x = ((event.clientX - box.left) / box.width) * 78;
  const y = ((event.clientY - box.top) / box.height) * 71;
  const knitted = gifts().filter((g) => !g.problem);
  const at = layout(knitted.length).findIndex((s) => x >= s.x && x < s.x + 13 && y >= s.y && y < s.y + 13);
  if (at >= 0) document.getElementById(`gift-${knitted[at].id}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
});
let resizing;
window.addEventListener("resize", () => {
  clearTimeout(resizing);
  resizing = setTimeout(() => draw(canvas, gifts().filter((g) => !g.problem)), 150);
});
$("lights").append(...Array.from({ length: 24 }, () => make("i")));
load();
