// Pixel UI icons: compass rose (24x24) and status badges (12x12). Run: node art-preview/icons.js -> art-preview/icons.png
"use strict";
const path = require("path");
const P = require(path.join(process.env.USERPROFILE || "", ".claude/skills/codixel/core/pixel.js"));

// Same outline and material colours as the map sprites (art-preview/sprites.js), light from the top left.
const PAL = {
  k: [36, 26, 44], y: [255, 240, 160], g: [255, 206, 84], G: [186, 122, 44], s: [226, 230, 238], S: [140, 148, 168],
  r: [226, 76, 62], R: [146, 40, 54], c: [150, 238, 255], C: [64, 150, 214], b: [40, 76, 150], w: [246, 238, 216], W: [178, 162, 138],
  m: [200, 192, 176], M: [128, 122, 124], t: [140, 92, 58], n: [30, 36, 66], e: [130, 255, 170],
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

module.exports = { ICONS, PAL };

if (require.main === module) {
  const toBuf = (rows) => { const b = new P.Buf(rows[0].length, rows.length); rows.forEach((r, y) => [...r].forEach((ch, x) => { if (ch !== ".") b.pset(x, y, PAL[ch]); })); return b; };
  const names = Object.keys(ICONS);
  // In context: each badge at 1x beside 11px-high text bars on the two panel colours; compass at 1x on both.
  const chips = (bg, ink) => {
    const b = new P.Buf(6 * 60 + 8, 44);
    b.rect(0, 0, b.w, b.h, bg);
    names.filter((n) => n !== "compass").forEach((n, i) => { b.sprite(toBuf(ICONS[n]), 6 + i * 60, 6); b.rect(21 + i * 60, 9, 21 + i * 60 + 30, 15, ink); });
    b.sprite(toBuf(ICONS.compass), 6, 18); b.rect(34, 24, 90, 32, ink);
    return b;
  };
  const sheet = P.sheet([
    ...names.map((n) => ({ buf: toBuf(ICONS[n]), label: n, scale: n === "compass" ? 6 : 10 })),
    { buf: chips([24, 28, 38], [200, 190, 170]), label: "1x on night panel (bars = text)", scale: 2 },
    { buf: chips([240, 230, 206], [70, 54, 40]), label: "1x on day panel", scale: 2 },
  ], { cols: 4 });
  P.save(sheet, path.join(__dirname, "icons.png"));
  // The web app's copies, shown with image-rendering: pixelated at whole multiples of their size.
  const dir = path.join(__dirname, "../web/public/assets/icons");
  require("fs").mkdirSync(dir, { recursive: true });
  for (const n of names) P.save(toBuf(ICONS[n]), path.join(dir, `${n}.png`));
  for (const n of names) console.log(n.padEnd(8), "edges", JSON.stringify(Object.fromEntries(Object.entries(P.edgeCheck(toBuf(ICONS[n]))).map(([k, v]) => [k, v.length]))));
}
