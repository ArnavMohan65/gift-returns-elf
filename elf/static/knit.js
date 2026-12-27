// Draws the sweater one stitch at a time. Each patch loses stitches as its deadline nears.

const COLS = 78;
const ROWS = 66;
const PATCH = 13;
const YARN = {
  red: "#c4161c", green: "#0b7a3b", cream: "#fff3d6", gold: "#ffc21a",
  pink: "#ff5fa2", blue: "#1d5fd1", dark: "#3a0d12", brown: "#8a4b1f",
};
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

export function wear(gift) {
  // How much of the patch is gone, from 0 (whole) to 1 (a hole).
  if (gift.decision === "keep" || gift.decision === "done") return 0;
  if (gift.days_left === null || gift.days_left === undefined) return 0.12;
  if (gift.days_left < 0) return 1;
  return Math.max(0, Math.min(0.75, 0.75 * (1 - gift.days_left / 21)));
}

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

function onSweater(x, y) {
  const mid = Math.abs(x - (COLS - 1) / 2);
  if (y < 5 && mid < 9 - y * 0.5) return false; // neck
  if (y < 4) return mid < 15 + y * 2;
  const body = mid < 24;
  const shoulder = 23 + (y - 4) * 0.95;
  const sleeve = mid < Math.min(38.6, shoulder) && mid > 25.5 && y < 47 && mid > (y - 9) * 0.55 + 15;
  return body || sleeve || (y < 14 && mid < Math.min(38.6, shoulder));
}

function background(x, y) {
  const mid = Math.abs(x - (COLS - 1) / 2);
  if (y > ROWS - 5 || (y > 42 && mid > 25)) return y % 2 ? "green" : "gold"; // cuffs and hem
  if (y < 7 && mid < 12) return y % 2 ? "green" : "gold"; // collar
  const row = y % 16;
  if (row === 0 || row === 8) return x % 2 ? "cream" : "red";
  if (row === 4) return x % 4 === 0 ? "gold" : "green";
  if (row === 12) return x % 6 < 2 ? "pink" : "green";
  return row > 8 ? "green" : "red";
}

export function layout(count) {
  // Rows of three down the front. More than nine gifts share the sleeves' overflow line.
  return Array.from({ length: Math.min(count, 9) }, (_, i) => ({
    x: 17 + (i % 3) * 15,
    y: 14 + Math.floor(i / 3) * 16,
  }));
}

function stitch(ctx, x, y, size, colour) {
  const w = size;
  const left = x * w;
  const top = y * w;
  ctx.fillStyle = colour;
  for (const side of [-1, 1]) {
    ctx.beginPath();
    const cx = left + w / 2;
    ctx.moveTo(cx, top + w * 1.12);
    ctx.quadraticCurveTo(cx + side * w * 0.52, top + w * 0.7, cx + side * w * 0.5, top + w * 0.02);
    ctx.quadraticCurveTo(cx + side * w * 0.1, top + w * 0.2, cx, top + w * 0.62);
    ctx.fill();
  }
}

export function draw(canvas, gifts) {
  const shown = gifts.slice(0, 9);
  const spots = layout(shown.length);
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  const size = Math.max(3, Math.floor((canvas.clientWidth * ratio) / COLS));
  canvas.width = size * COLS;
  canvas.height = size * (ROWS + 5);
  const ctx = canvas.getContext("2d");
  const threads = [];

  for (let y = 0; y < ROWS; y += 1) {
    for (let x = 0; x < COLS; x += 1) {
      if (!onSweater(x, y)) continue;
      let yarn = background(x, y);
      let gone = false;
      const at = spots.findIndex((s) => x >= s.x && x < s.x + PATCH && y >= s.y && y < s.y + PATCH);
      if (at >= 0) {
        const gift = shown[at];
        const px = x - spots[at].x;
        const py = y - spots[at].y;
        const edge = px === 0 || py === 0 || px === PATCH - 1 || py === PATCH - 1;
        const safe = gift.decision === "keep" || gift.decision === "done";
        const seed = seedOf(gift.id);
        const base = safe ? "gold" : ["cream", "pink", "blue"][at % 3];
        const letter = (PICTURES[gift.motif] || PICTURES.present)[py - 2]?.[px - 2];
        yarn = edge ? (safe ? "green" : "dark") : LETTERS[letter] || base;
        if (yarn === base && letter && letter !== ".") yarn = "dark";
        // Unravel from the bottom up, unevenly, the way a pulled thread runs.
        const order = noise(seed, px, py) * 0.45 + (1 - py / (PATCH - 1)) * 0.55;
        gone = order < wear(gift);
        if (gone && py === PATCH - 1 && px % 3 === 1) threads.push([x, y, YARN[base], seed + px]);
      }
      if (gone) {
        ctx.fillStyle = "#1b0508";
        ctx.fillRect(x * size, y * size, size, size);
      } else {
        stitch(ctx, x, y, size, YARN[yarn]);
      }
    }
  }

  ctx.lineWidth = size * 0.45;
  ctx.lineCap = "round";
  for (const [x, y, colour, seed] of threads) {
    const long = 2 + noise(seed, 1, 1) * 3;
    ctx.strokeStyle = colour;
    ctx.beginPath();
    ctx.moveTo((x + 0.5) * size, (y - 1) * size);
    ctx.bezierCurveTo((x + 2.5) * size, (y + 1) * size, (x - 2) * size, (y + long * 0.6) * size, (x + 0.8) * size, (y + long) * size);
    ctx.stroke();
  }
  return { spots, size };
}
