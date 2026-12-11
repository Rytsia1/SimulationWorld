// Pixel UI icons: compass rose (24x24) and status badges (12x12). Run: node art-preview/icons.js -> art-preview/icons.png
"use strict";
const path = require("path");
const P = require(path.join(process.env.USERPROFILE || "", ".claude/skills/codixel/core/pixel.js"));

// Same outline and material colours as the map sprites (art-preview/sprites.js), light from the top left.
const PAL = {
  k: [36, 26, 44], y: [255, 240, 160], g: [255, 206, 84], G: [186, 122, 44], s: [226, 230, 238], S: [140, 148, 168],
  r: [226, 76, 62], R: [146, 40, 54], c: [150, 238, 255], C: [64, 150, 214], b: [40, 76, 150], w: [246, 238, 216], W: [178, 162, 138],
  m: [200, 192, 176], M: [128, 122, 124], t: [140, 92, 58], n: [30, 36, 66], e: [130, 255, 170],
  p: [176, 126, 236], P: [90, 52, 150], f: [255, 150, 44], F: [214, 70, 46],
};
const G = (w, h = w) => Array.from({ length: h }, () => Array(w).fill("."));
const set = (g, x, y, c) => y >= 0 && y < g.length && x >= 0 && x < g[0].length && (g[y][x] = c);
const outline = (g) => { const o = g.map((r) => r.slice()); for (let y = 0; y < g.length; y++) for (let x = 0; x < g[0].length; x++) { if (g[y][x] !== ".") continue; if ([[1, 0], [-1, 0], [0, 1], [0, -1]].some(([dx, dy]) => { const v = g[y + dy]?.[x + dx]; return v && v !== "." && v !== "k"; })) o[y][x] = "k"; } return o.map((r) => r.join("")); };
const fromRows = (rows) => rows.map((r) => [...r]);

const ICONS = {};

ICONS.crown = outline(fromRows([
  "............",
  "............",
  "..y..y...y..",
  ".yg.ygg.yg..",
  ".gg.gGg.gG..",
  ".ggggggggGG.",
  ".grggCgggrG.",
  ".ggggggggGG.",
  ".GGGGGGGGGG.",
  "............",
  "............",
  "............",
]));

ICONS.swords = (() => {
  const g = G(12);
  for (let i = 0; i <= 6; i++) { set(g, 1 + i, 1 + i, i < 6 ? "s" : "S"); set(g, 10 - i, 1 + i, "S"); }
  set(g, 2, 1, "s"); set(g, 9, 1, "s");
  // crossguards, grips, pommels
  for (const [x, y, c] of [[6, 8, "g"], [8, 6, "G"], [8, 8, "t"], [9, 9, "t"], [10, 10, "g"], [5, 8, "G"], [3, 6, "g"], [3, 8, "t"], [2, 9, "t"], [1, 10, "g"]]) set(g, x, y, c);
  return outline(g);
})();

ICONS.crystal = (() => {
  const g = G(12);
  const widths = [0, 1, 2, 2, 2, 2, 2, 1, 0];
  widths.forEach((w, i) => { const y = 1 + i; for (let x = 5 - w; x <= 6 + w; x++) set(g, x, y, x <= 5 ? (i < 3 ? "w" : "c") : i > 5 ? "b" : "C"); });
  set(g, 5, 2, "w");
  for (const [x, y] of [[1, 3], [10, 7], [2, 9]]) set(g, x, y, "c");
  return outline(g);
})();

// Dragon head in profile facing right: swept-back horns, gold eye, long snout, open jaw with a fang.
ICONS.dragon = outline(fromRows([
  "............",
  ".w..........",
  ".Ww.w.......",
  "..WwWrr.....",
  "..rrrrrrr...",
  ".rryrrrrrrr.",
  ".rrrrrrrrRR.",
  ".rrrRR......",
  ".RrrrrRwRR..",
  "..RRR.......",
  "............",
  "............",
]));

ICONS.ruins = outline(fromRows([
  "............",
  "............",
  "..mm.m......",
  "..mmMM......",
  "..mMmM...M..",
  "..mMmM..mM..",
  "..mMmM..mM..",
  "..mMmM..mM..",
  ".mmmmMM.mMM.",
  "............",
  "............",
  "............",
]));

ICONS.skull = outline(fromRows([
  "............",
  "...wwwww....",
  "..wwwwwwW...",
  "..wwwwwwW...",
  "..wnnwnnW...",
  "..wnewneW...",
  "..wwwnwwW...",
  "...wWWWW....",
  "...wnwnW....",
  "............",
  "............",
  "............",
]));

// Compass rose: brass ring, long cardinal points (north red), short diagonal steel points, gold hub.
ICONS.compass = (() => {
  const N = 24, c = 11.5, g = G(N);
  for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
    const d = Math.hypot(x - c, y - c);
    if (d > 10 && d <= 11.2) set(g, x, y, (x - c) + (y - c) < -3 ? "y" : (x - c) + (y - c) < 4 ? "g" : "G");
    else if (d <= 10) set(g, x, y, "n");
  }
  const point = (ang, len, half, lit, shade) => {
    // A thin kite from the hub to the tip; the half facing the light is lit.
    const ux = Math.cos(ang), uy = Math.sin(ang);
    for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
      const px = x - c, py = y - c, along = px * ux + py * uy, across = -px * uy + py * ux;
      if (along < 0 || along > len) continue;
      const w = half * (1 - along / len);
      if (Math.abs(across) > w + 0.15) continue;
      const litSide = (across < 0) === (ux - uy > 0 || (ux === 0 && uy < 0));
      set(g, x, y, litSide ? lit : shade);
    }
  };
  for (const a of [-3 * Math.PI / 4, -Math.PI / 4, Math.PI / 4, 3 * Math.PI / 4]) point(a, 8, 2, "s", "S");
  point(-Math.PI / 2, 11.2, 3, "r", "R");
  for (const a of [0, Math.PI / 2, Math.PI]) point(a, 11.2, 3, "g", "G");
  for (const [x, y, ch] of [[11, 11, "y"], [12, 11, "g"], [11, 12, "g"], [12, 12, "G"]]) set(g, x, y, ch);
  return outline(g);
})();


// ---- Expansion badges ---------------------------------------------------------------------------
const NEW = ["halo", "relic", "dagger", "horns", "mask", "moon", "scale"];
const disc12 = (g, cx, cy, r, pick) => { for (let y = 0; y < 12; y++) for (let x = 0; x < 12; x++) { const dx = x - cx, dy = y - cy; if (dx * dx + dy * dy <= r * r) set(g, x, y, pick(dx, dy)); } };

ICONS.halo = (() => {
  const g = G(12);
  // A closed gold ring with a small feathered wing rising from each side.
  for (let y = 0; y < 12; y++) for (let x = 0; x < 12; x++) { const r = Math.hypot((x - 5.5) / 2.9, (y - 5) / 1.6); if (r > 0.5 && r <= 1.05) set(g, x, y, y < 5 ? "y" : "g"); }
  for (const [x, y] of [[2, 5], [1, 4], [1, 3], [0, 2], [2, 4], [1, 5], [2, 6]]) { set(g, x, y, "w"); set(g, 11 - x, y, "W"); }
  return outline(g);
})();

ICONS.relic = outline(fromRows([
  "............",
  ".gyyyyyyG...",
  ".ggggggGG...",
  ".ggcCcggG...",
  "..gggggG....",
  "....gG......",
  "....gG......",
  "...ggGG.....",
  "..gggGGG....",
  "............",
  "............",
  "............",
]));

ICONS.dagger = (() => {
  const g = G(12);
  for (let i = 0; i < 5; i++) { set(g, 9 - i, 1 + i, "s"); set(g, 10 - i, 1 + i, "S"); }
  set(g, 10, 0, "s");
  for (const [x, y] of [[3, 5], [4, 6], [5, 7]]) set(g, x, y, "g");
  set(g, 3, 7, "r"); set(g, 2, 8, "R");
  set(g, 1, 9, "g");
  return outline(g);
})();

ICONS.horns = (() => {
  const g = G(12);
  // Two separate horns curving out and up from their bases, a flame rising between them.
  const horn = [[3, 9], [2, 8], [2, 7], [1, 6], [1, 5], [1, 4], [2, 3], [2, 2]];
  horn.forEach(([x, y], i) => { set(g, x, y, "w"); if (i < 5) set(g, x + 1, y, "W"); set(g, 11 - x, y, "W"); if (i < 5) set(g, 10 - x, y, "M"); });
  for (const [x, y, c] of [[5, 9, "F"], [6, 9, "F"], [5, 8, "f"], [6, 8, "F"], [5, 7, "y"], [6, 7, "f"], [5, 6, "f"], [6, 5, "F"]]) set(g, x, y, c);
  return outline(g);
})();

ICONS.mask = (() => {
  const g = G(12);
  // Tragedy (violet, behind, lower right): rows as [y, x0, x1]; frown turns down.
  for (const [y, x0, x1] of [[4, 6, 9], [5, 5, 10], [6, 5, 10], [7, 5, 10], [8, 5, 10], [9, 6, 9], [10, 7, 8]]) for (let x = x0; x <= x1; x++) set(g, x, y, x >= x1 - 1 ? "P" : "p");
  for (const [x, y] of [[6, 6], [9, 6], [7, 8], [8, 8], [6, 9], [9, 9]]) set(g, x, y, "n");
  // Comedy (white, front, upper left): grin turns up.
  for (const [y, x0, x1] of [[1, 2, 5], [2, 1, 6], [3, 1, 6], [4, 1, 6], [5, 1, 6], [6, 2, 5], [7, 3, 4]]) for (let x = x0; x <= x1; x++) set(g, x, y, x === x1 ? "W" : "w");
  for (const [x, y] of [[2, 3], [5, 3], [2, 5], [5, 5], [3, 6], [4, 6]]) set(g, x, y, "n");
  return outline(g);
})();

ICONS.moon = (() => {
  const g = G(12);
  // Blood crescent: a disc with a disc cut out to its right, silver rim on the lit (left) edge.
  disc12(g, 5.5, 5.5, 4.5, (dx, dy) => (dx < -3.2 ? "w" : dx + dy < -1 ? "r" : "R"));
  disc12(g, 7.6, 5.5, 3.6, () => ".");
  return outline(g);
})();

ICONS.scale = outline(fromRows([
  "............",
  ".....y......",
  ".gggggGGGGG.",
  ".G...g....G.",
  ".G...g....G.",
  "gggG.g...gggG",
  ".GG..g....GG.",
  ".....g......",
  "...ggGGG....",
  "............",
  "............",
  "............",
].map((r) => r.slice(0, 12))));

module.exports = { ICONS, PAL, NEW };

if (require.main === module) {
  const toBuf = (rows) => { const b = new P.Buf(rows[0].length, rows.length); rows.forEach((r, y) => [...r].forEach((ch, x) => { if (ch !== ".") b.pset(x, y, PAL[ch]); })); return b; };
  const names = Object.keys(ICONS);
  // In context: each badge at 1x beside 11px-high text bars on the two panel colours; compass at 1x on both.
  const chips = (bg, ink) => {
    const badges = names.filter((n) => n !== "compass");
    const b = new P.Buf(badges.length * 60 + 8, 44);
    b.rect(0, 0, b.w, b.h, bg);
    badges.forEach((n, i) => { b.sprite(toBuf(ICONS[n]), 6 + i * 60, 6); b.rect(21 + i * 60, 9, 21 + i * 60 + 30, 15, ink); });
    b.sprite(toBuf(ICONS.compass), 6, 18); b.rect(34, 24, 90, 32, ink);
    return b;
  };
  const zoomed = P.sheet(names.map((n) => ({ buf: toBuf(ICONS[n]), label: NEW.includes(n) ? `new ${n}` : n, scale: n === "compass" ? 6 : 10 })), { cols: 7 });
  const inApp = P.sheet([
    { buf: chips([24, 28, 38], [200, 190, 170]), label: "1x on night panel (bars = text)", scale: 2 },
    { buf: chips([240, 230, 206], [70, 54, 40]), label: "1x on day panel", scale: 2 },
  ], { cols: 1 });
  const sheet = P.sheet([zoomed, inApp], { cols: 1, scale: 1 });
  P.save(sheet, path.join(__dirname, "icons.png"));
  for (const n of names) console.log(n.padEnd(8), "edges", JSON.stringify(Object.fromEntries(Object.entries(P.edgeCheck(toBuf(ICONS[n]))).map(([k, v]) => [k, v.length]))));
  if (!process.argv.includes("--emit")) { console.log("preview only - run with --emit to write web/public/assets/icons"); return; }
  // The web app's copies, shown with image-rendering: pixelated at whole multiples of their size.
  const dir = path.join(__dirname, "../web/public/assets/icons");
  require("fs").mkdirSync(dir, { recursive: true });
  for (const n of names) P.save(toBuf(ICONS[n]), path.join(dir, `${n}.png`));
  console.log("emitted", names.length, "icons");
}
