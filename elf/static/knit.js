import { rehomed, settled } from "/sums.js";

// Draws the sweater one stitch at a time. He has a face, and he knows what's coming.

const COLS = 96;
const PATCH = 13;
const STEP = 15;
const ACROSS = 4;
const MOST = 12;
const TOP = 27; // first row of patches, below the face
const BODY = 31; // half the body's width
const YARN = {
  red: "#e0141c", green: "#0a8f43", cream: "#fff3d6", gold: "#ffc21a", pink: "#ff4f9d",
  blue: "#1f66e5", dark: "#2b0a0d", brown: "#8a4b1f", lime: "#b6f20d", orange: "#ff7a1a",
};
const BULBS = ["gold", "pink", "lime", "blue", "orange"];

// Nine by nine pictures. Letters pick a yarn; dots leave the patch colour showing.
const LETTERS = { r: "red", g: "green", c: "cream", y: "gold", p: "pink", b: "blue", d: "dark", n: "brown" };
const PICTURES = {
  mug: [".c..c..c.", "..c..c...", ".rrrrrr..", ".rccccrrr", ".rrrrrr.r", ".rccccr.r", ".rrrrrrrr", ".rrrrrr..", "..rrrr..."],
  sock: ["..ccccc..", "..ccccc..", "..rrrrr..", "..ggggg..", "..rrrrr..", "..ggggg..", ".rrrrrr..", "ccrrrrr..", "ccrrrr..."],
  candle: ["....y....", "...yry...", "....y....", "....d....", "...ccc...", "...ccc...", "...ccc...", "..bcccb..", "..bbbbb.."],
  gadget: ["ddddddddd", "dbbbbbbbd", "dbcbbbcbd", "dbbbbbbbd", "dbcbbbcbd", "dbbcccbbd", "ddddddddd", "...ddd...", "..ddddd.."],
  toy: [".nn...nn.", ".nnnnnnn.", "..ndndn..", "..nnnnn..", "..ncdcn..", "...nnn...", ".nnnnnnn.", ".n.nnn.n.", "..nn.nn.."],
  book: [".........", "bbbb.bbbb", "bcccbcccb", "bcccbcccb", "bcccbcccb", "bcccbcccb", "bcccbcccb", "bbbbbbbbb", "....b...."],
  jewel: ["...ccc...", "..ccbcc..", "...ccc...", "...yyy...", "..y...y..", ".y.....y.", ".y.....y.", "..y...y..", "...yyy..."],
  kitchen: ["....d....", "..ddddd..", ".ccccccc.", "ddcccccdd", "d.ccccc.d", "ddcccccdd", "..ccccc..", "..ccccc..", "...ddd..."],
  present: ["..yy.yy..", "...yyy...", "rrrryrrrr", "rrrryrrrr", "yyyyyyyyy", "rrrryrrrr", "rrrryrrrr", "rrrryrrrr", "rrrryrrrr"],
};
const FONT = {
  A: "01110100011000111111100011000110001", B: "11110100011000111110100011000111110",
  C: "01111100001000010000100001000001111", D: "11110100011000110001100011000111110",
  E: "11111100001000011110100001000011111", F: "11111100001000011110100001000010000",
  G: "01111100001000010011100011000101111", H: "10001100011000111111100011000110001",
  I: "11111001000010000100001000010011111", K: "10001100101010011000101001001010001",
  L: "10000100001000010000100001000011111", M: "10001110111010110101100011000110001",
  N: "10001110011010110011100011000110001", O: "01110100011000110001100011000101110",
  P: "11110100011000111110100001000010000", R: "11110100011000111110101001001010001",
  S: "01111100001000001110000010000111110", T: "11111001000010000100001000010000100",
  U: "10001100011000110001100011000101110", V: "10001100011000110001100010101000100",
  W: "10001100011000110101101011101110001", X: "10001010100010000100001000101010001",
  Y: "10001100010101000100001000010000100", "!": "00100001000010000100001000000000100",
  0: "01110100011001110101110011000101110", 1: "00100011000010000100001000010001110",
  2: "01110100010000100110010001000011111", 3: "11110000010000101110000010000111110",
  4: "00010001100101010010111110001000010", 5: "11111100001111000001000011000101110",
  6: "01110100001000011110100011000101110", 7: "11111000010001000100010000100001000",
  8: "01110100011000101110100011000101110", 9: "01110100011000101111000010000101110",
  $: "00100011111010001110001011111000100", "£": "00110010010100011100010000100011111",
  "€": "00111010001111001000111100100000111", "+": "00000001000010011111001000010000000",
  " ": "0".repeat(35),
};

export function wear(gift) {
  // How much of the patch is gone, from 0 (whole) to 1 (a hole).
  if (settled(gift)) return 0;
  if (gift.days_left === null || gift.days_left === undefined) return 0.12;
  if (gift.days_left < 0) return patched(gift) ? 0 : 1;
  return Math.max(0, Math.min(0.8, 0.8 * (1 - gift.days_left / 21)));
}

// A hole gets a few days of moths before he sews the parcel over it.
const patched = (gift) => rehomed(gift) && (gift.decision === "regift" || gift.days_left <= -3);

function noise(seed, x, y) {
  let h = seed ^ Math.imul(x + 1, 374761393) ^ Math.imul(y + 1, 668265263);
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}

function seedOf(text) {
  let h = 2166136261;
  for (const c of text) h = Math.imul(h ^ c.codePointAt(0), 16777619);
  return h;
}

const rowsFor = (count) => Math.max(2, Math.ceil(Math.min(count, MOST) / ACROSS));
const heightFor = (count) => TOP + rowsFor(count) * STEP + 15;

export function layout(count) {
  return Array.from({ length: Math.min(count, MOST) }, (_, i) => ({
    x: 19 + (i % ACROSS) * STEP,
    y: TOP + Math.floor(i / ACROSS) * STEP,
  }));
}

export function patchAt(gifts, across, down) {
  // Which gift is under a point, given as fractions of the canvas.
  const x = across * COLS;
  const y = down * (heightFor(gifts.length) + 4);
  return gifts[layout(gifts.length).findIndex((s) => x >= s.x && x < s.x + PATCH && y >= s.y && y < s.y + PATCH)];
}

function part(x, y, rows) {
  const mid = Math.abs(x - (COLS - 1) / 2);
  if (y < 6 && mid < 11 - y * 0.6) return null; // the neck hole
  if (y < 5) return mid < 17 + y * 2.6 ? "collar" : null;
  if (mid < BODY) return y >= rows - 12 ? "hem" : "body";
  const outer = Math.min(47.6, 29 + (y - 4) * 1.15);
  if (mid > outer || y > rows - 14) return null;
  if (mid < BODY + 2 && y > 18) return null; // the gap under the arm
  return y > rows - 19 ? "cuff" : "sleeve";
}

function wool(kind, x, y, rows) {
  if (kind === "collar" || kind === "cuff") return x % 2 ? "pink" : "lime";
  if (kind === "sleeve") {
    const slant = (Math.abs(x - (COLS - 1) / 2) + y) % 12;
    return slant < 4 ? "pink" : slant < 6 ? "cream" : slant < 10 ? "lime" : "orange";
  }
  if (kind === "hem") return y === rows - 12 || y === rows - 1 ? (x % 2 ? "gold" : "red") : "blue";
  if (y > TOP - 4 && y < TOP - 1) return (x + y) % 4 < 2 ? "gold" : "red";
  if (y < TOP - 3) return x % 8 === y % 8 && y % 4 === 0 ? "cream" : "green";
  return (x + (y % 12 < 6 ? y : -y) + 96) % 6 < 2 ? "orange" : "red";
}

function shade(colour, by) {
  const n = parseInt(colour.slice(1), 16);
  return `rgb(${[n >> 16, (n >> 8) & 255, n & 255].map((v) => Math.round(v * by)).join(" ")})`;
}

const stamps = new Map();
function stamp(size, colour) {
  // One stitch, drawn once per size and colour, then copied.
  const key = `${size}${colour}`;
  if (stamps.has(key)) return stamps.get(key);
  if (stamps.size > 60) stamps.clear();
  const tile = document.createElement("canvas");
  tile.width = size;
  tile.height = Math.ceil(size * 1.2);
  const ctx = tile.getContext("2d");
  ctx.fillStyle = shade(colour, 0.62);
  ctx.fillRect(0, 0, size, size);
  for (const side of [-1, 1]) {
    ctx.fillStyle = side < 0 ? colour : shade(colour, 0.86);
    const mid = size / 2;
    ctx.beginPath();
    ctx.moveTo(mid, size * 1.14);
    ctx.quadraticCurveTo(mid + side * size * 0.54, size * 0.72, mid + side * size * 0.5, 0);
    ctx.quadraticCurveTo(mid + side * size * 0.08, size * 0.2, mid, size * 0.62);
    ctx.fill();
  }
  stamps.set(key, tile);
  return tile;
}

function letters(text, startX, startY, put) {
  [...text].forEach((c, i) => {
    const bits = FONT[c];
    if (!bits) return;
    for (let k = 0; k < 35; k += 1) if (bits[k] === "1") put(startX + i * 6 + (k % 5), startY + Math.floor(k / 5));
  });
}

function mood(gifts) {
  // 0 smug, 1 uneasy, 2 worried, 3 screaming.
  const open = gifts.filter((g) => !settled(g) && g.days_left !== null && g.days_left !== undefined);
  const soon = Math.min(99, ...open.filter((g) => g.days_left >= 0).map((g) => g.days_left));
  const lost = open.filter((g) => g.days_left < 0).length;
  if (soon <= 1 || lost >= 3) return 3;
  if (soon <= 4 || lost >= 2) return 2;
  return soon <= 10 || lost ? 1 : 0;
}

const MOUTHS = [
  ["d........d", ".dd....dd.", "...dddd..."],
  ["..........", "dddddddddd", ".........."],
  ["...dddd...", ".dd....dd.", "d........d"],
  ["..dddddd..", ".drrrrrrd.", "drrrrrrrrd", "drrppppr.d", ".dppppppd.", "..dddddd.."],
];

export class Sweater {
  constructor(canvas) {
    this.canvas = canvas;
    this.still = document.createElement("canvas");
    this.reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    this.gifts = [];
    this.seen = true;
    this.last = 0;
    new IntersectionObserver(([e]) => { this.seen = e.isIntersecting; }).observe(canvas);
    const loop = (now) => {
      // Ten frames a second is plenty for lights, eyes and one moth.
      if (this.seen && !this.reduced.matches && now - this.last > 100) { this.last = now; this.frame(now); }
      requestAnimationFrame(loop);
    };
    requestAnimationFrame(loop);
  }

  shock() {
    // Something appalling was suggested. calm() or the next draw() ends it.
    this.mood = 3;
    this.knit(this.hem);
    this.frame(performance.now());
  }

  calm() {
    this.draw(this.all, this.hem);
  }

  draw(gifts, hem = "") {
    this.all = gifts;
    this.hem = hem;
    this.gifts = gifts.slice(0, MOST);
    this.spots = layout(gifts.length);
    this.rows = heightFor(gifts.length);
    this.mood = mood(gifts);
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    this.canvas.style.aspectRatio = `${COLS} / ${this.rows + 4}`;
    this.size = Math.max(3, Math.floor((this.canvas.clientWidth * ratio) / COLS));
    for (const c of [this.canvas, this.still]) {
      c.width = this.size * COLS;
      c.height = this.size * (this.rows + 4);
    }
    this.knit(hem);
    this.frame(performance.now());
  }

  put(ctx, x, y, yarn) {
    ctx.drawImage(stamp(this.size, YARN[yarn]), x * this.size, y * this.size);
  }

  knit(hem) {
    const ctx = this.still.getContext("2d");
    const { size, rows, spots } = this;
    this.threads = [];
    this.holes = [];
    for (let y = 0; y < rows; y += 1) {
      for (let x = 0; x < COLS; x += 1) {
        const kind = part(x, y, rows);
        if (!kind) continue;
        const at = spots.findIndex((s) => x >= s.x && x < s.x + PATCH && y >= s.y && y < s.y + PATCH);
        if (at < 0) this.put(ctx, x, y, wool(kind, x, y, rows));
        else this.patch(ctx, this.gifts[at], at, x, y);
      }
    }
    letters(hem, Math.round((COLS - hem.length * 6 + 1) / 2), rows - 10, (x, y) => this.put(ctx, x, y, "gold"));
    // The mouth, knitted on under the eyes.
    const lines = MOUTHS[this.mood];
    lines.forEach((line, dy) => [...line].forEach((c, dx) => {
      if (c !== ".") this.put(ctx, 43 + dx, (this.mood === 3 ? 17 : 19) + dy, LETTERS[c]);
    }));
    ctx.lineWidth = size * 0.5;
    ctx.lineCap = "round";
    spots.forEach((s, i) => {
      if (settled(this.gifts[i]) && !patched(this.gifts[i])) for (const [dx, dy] of [[0, 0], [PATCH, 0], [0, PATCH], [PATCH, PATCH]]) this.pompom(ctx, s.x + dx, s.y + dy, 1.7, "gold");
    });
    this.pompom(ctx, 17, 9, 4, "gold");
    this.pompom(ctx, COLS - 17, 9, 4, "gold");
    for (let x = 18; x <= 78; x += 4) this.pompom(ctx, x, rows + 1, 1.7, BULBS[(x / 2) % 5 | 0]);
  }

  patch(ctx, gift, at, x, y) {
    const { size } = this;
    const px = x - this.spots[at].x;
    const py = y - this.spots[at].y;
    const edge = px === 0 || py === 0 || px === PATCH - 1 || py === PATCH - 1;
    const safe = settled(gift);
    const seed = seedOf(gift.id);
    if (patched(gift)) {
      // Brown paper, a pink bow and stitches nobody is proud of.
      const bow = PICTURES.present[py - 2]?.[px - 2] === "y";
      this.put(ctx, x, y, edge ? ((px + py) % 3 ? "cream" : "dark") : bow ? "pink" : (px + py) % 5 ? "brown" : "orange");
      return;
    }
    const base = safe ? "gold" : ["cream", "pink", "blue", "lime"][(at + Math.floor(at / ACROSS)) % 4];
    const letter = (PICTURES[gift.motif] || PICTURES.present)[py - 2]?.[px - 2];
    let yarn = edge ? (safe ? "green" : "dark") : LETTERS[letter] || base;
    if (yarn === base && letter && letter !== ".") yarn = "dark";
    // Unravel from the bottom up, unevenly, the way a pulled thread runs.
    const order = noise(seed, px, py) * 0.45 + (1 - py / (PATCH - 1)) * 0.55;
    if (order >= wear(gift)) {
      this.put(ctx, x, y, yarn);
      return;
    }
    ctx.fillStyle = "#16030a";
    ctx.fillRect(x * size, y * size, size, size);
    if (py === PATCH - 1 && px % 3 === 1) this.threads.push([x, y, YARN[base], seed + px]);
    if (gift.days_left < 0 && px === 6 && py === 6) this.holes.push([x, y, seed]);
  }

  pompom(ctx, x, y, r, yarn) {
    const { size } = this;
    ctx.lineWidth = Math.max(1, size * 0.28);
    for (let i = 0; i < 46; i += 1) {
      const a = i * 2.4;
      const long = r * (0.55 + 0.45 * noise(i, x, y));
      ctx.strokeStyle = i % 3 ? YARN[yarn] : shade(YARN[yarn], 0.72);
      ctx.beginPath();
      ctx.moveTo(x * size, y * size);
      ctx.lineTo((x + Math.cos(a) * long) * size, (y + Math.sin(a) * long) * size);
      ctx.stroke();
    }
  }

  frame(now) {
    if (!this.size) return;
    const ctx = this.canvas.getContext("2d");
    ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
    ctx.drawImage(this.still, 0, 0);
    const beat = this.reduced.matches ? 0 : now / 1000;
    this.lights(ctx, beat);
    this.face(ctx, beat);
    this.dangle(ctx, beat);
    this.holes.forEach(([x, y, seed]) => this.moth(ctx, x, y, seed, beat));
  }

  lights(ctx, beat) {
    const { size } = this;
    const fast = [1.2, 2, 3.5, 7][this.mood];
    for (let i = 0; i < 17; i += 1) {
      const x = 18 + i * 3.7;
      const y = 8.2 + Math.sin((i / 16) * Math.PI) * 2.2 - (i % 2) * 0.6;
      const lit = (Math.floor(beat * fast) + i) % 3 !== 0;
      ctx.save();
      ctx.fillStyle = lit ? YARN[BULBS[i % 5]] : shade(YARN[BULBS[i % 5]], 0.4);
      if (lit) { ctx.shadowColor = ctx.fillStyle; ctx.shadowBlur = size * 2.4; }
      ctx.beginPath();
      ctx.ellipse(x * size, y * size, size * 0.85, size * 1.25, 0, 0, 7);
      ctx.fill();
      ctx.restore();
    }
  }

  face(ctx, beat) {
    const { size } = this;
    const shake = this.mood === 3 ? Math.sin(beat * 40) * 0.35 : 0;
    // He can't stop looking at whichever gift goes next.
    const open = this.gifts.map((g, i) => [g, this.spots[i]]).filter(([g]) => !settled(g) && g.days_left >= 0 && g.days_left !== null);
    const next = open.sort((a, b) => a[0].days_left - b[0].days_left)[0]?.[1];
    const blink = beat % 4.2 < 0.16;
    for (const cx of [36, 60]) {
      const cy = 15.5;
      const r = this.mood === 3 ? 5.4 : 4.7;
      const dx = next ? next.x + 6 - cx : 0;
      const dy = next ? next.y + 6 - cy : 1;
      const far = Math.hypot(dx, dy) || 1;
      ctx.beginPath();
      ctx.arc((cx + shake) * size, cy * size, r * size, 0, 7);
      ctx.fillStyle = blink ? YARN.green : "#fff";
      ctx.fill();
      ctx.lineWidth = size * 0.7;
      ctx.strokeStyle = YARN.dark;
      ctx.stroke();
      if (blink) continue;
      const pupil = [2.4, 2, 1.7, 1.1][this.mood];
      ctx.beginPath();
      ctx.arc((cx + shake + (dx / far) * (r - pupil - 0.6)) * size, (cy + (dy / far) * (r - pupil - 0.6)) * size, pupil * size, 0, 7);
      ctx.fillStyle = YARN.dark;
      ctx.fill();
      if (this.mood >= 2) {
        // Eyebrows, pitched for alarm.
        const side = cx < 48 ? 1 : -1;
        ctx.beginPath();
        ctx.moveTo((cx - side * 4.6) * size, (cy - r - 0.6) * size);
        ctx.lineTo((cx + side * 3.4) * size, (cy - r - 3) * size);
        ctx.lineWidth = size * 1.3;
        ctx.stroke();
      }
    }
    this.pompom(ctx, 48, 15.5, 2.6, "red");
  }

  dangle(ctx, beat) {
    const { size } = this;
    ctx.lineWidth = size * 0.5;
    ctx.lineCap = "round";
    for (const [x, y, colour, seed] of this.threads) {
      const long = 2 + noise(seed, 1, 1) * 4;
      const sway = Math.sin(beat * 1.6 + seed) * 0.8;
      ctx.strokeStyle = colour;
      ctx.beginPath();
      ctx.moveTo((x + 0.5) * size, (y - 1) * size);
      ctx.bezierCurveTo((x + 2.5) * size, (y + 1) * size, (x - 2 + sway) * size, (y + long * 0.6) * size, (x + 0.8 + sway) * size, (y + long) * size);
      ctx.stroke();
    }
  }

  moth(ctx, x, y, seed, beat) {
    // The window closed. Something has moved in.
    const { size } = this;
    const flap = 0.35 + 0.65 * Math.abs(Math.sin(beat * 7 + seed));
    const mx = (x + 0.5 + Math.sin(beat * 0.9 + seed) * 2.6) * size;
    const my = (y + 0.5 + Math.cos(beat * 1.3 + seed) * 2.2) * size;
    for (const side of [-1, 1]) {
      ctx.fillStyle = "#d9c7a0";
      ctx.beginPath();
      ctx.ellipse(mx + side * size * 1.5 * flap, my - size * 0.3, size * 1.6 * flap, size * 1.9, side * 0.5, 0, 7);
      ctx.fill();
      ctx.fillStyle = "#7d5c36";
      ctx.beginPath();
      ctx.arc(mx + side * size * 1.6 * flap, my - size * 0.4, size * 0.5 * flap, 0, 7);
      ctx.fill();
    }
    ctx.fillStyle = "#4a341d";
    ctx.beginPath();
    ctx.ellipse(mx, my, size * 0.5, size * 1.7, 0, 0, 7);
    ctx.fill();
  }
}

export function knitTitle(canvas, lines, worn) {
  // The title is knitted too, and it comes apart as money is lost.
  const cols = Math.max(...lines.map((l) => l.length)) * 6 + 5;
  const rows = lines.length * 9 + 2;
  const size = Math.max(3, Math.floor((canvas.clientWidth * Math.min(window.devicePixelRatio || 1, 2)) / cols));
  canvas.style.aspectRatio = `${cols} / ${rows}`;
  canvas.width = size * cols;
  canvas.height = size * rows;
  const ctx = canvas.getContext("2d");
  const on = new Set();
  lines.forEach((line, n) => letters(line, Math.round((cols - line.length * 6 + 1) / 2), 2 + n * 9, (x, y) => on.add(`${x},${y}`)));
  for (let y = 0; y < rows; y += 1) {
    for (let x = 0; x < cols; x += 1) {
      const rim = y === 0 || y === rows - 1;
      let yarn = rim ? BULBS[Math.floor(x / 2) % 5] : x === 0 || x === cols - 1 ? "lime" : "red";
      if (on.has(`${x},${y}`)) yarn = "gold";
      else if (on.has(`${x - 1},${y - 1}`)) yarn = "dark";
      if (noise(77, x, y) * 0.5 + (1 - y / rows) * 0.5 < worn * 0.62) continue;
      ctx.drawImage(stamp(size, YARN[yarn]), x * size, y * size);
    }
  }
}

export function wallpaper() {
  // A knitted tile for the page behind everything, quiet enough to read over.
  const size = 6;
  const tile = document.createElement("canvas");
  tile.width = size * 24;
  tile.height = size * 24;
  const ctx = tile.getContext("2d");
  const tree = ["....x....", "...xxx...", "..xxxxx..", "...xxx...", "..xxxxx..", ".xxxxxxx.", "....x...."];
  for (let y = 0; y < 24; y += 1) {
    for (let x = 0; x < 24; x += 1) {
      const a = tree[y - 2]?.[x - 1] === "x";
      const b = tree[y - 14]?.[x - 13] === "x";
      const fleck = (x + y * 5) % 24 === 0;
      ctx.drawImage(stamp(size, a ? "#5f2a9c" : b ? "#7a2374" : fleck ? "#7c4bb8" : "#4a1c80"), x * size, y * size);
    }
  }
  return tile.toDataURL();
}
