// Map sprite atlas source. Run: node art-preview/sprites.js  -> art-preview/atlas.png + atlas.gif + sprites.json
// Sprites are char grids; colours come from PAL. 'B'/'b' = faction banner light/dark (filled at runtime).
"use strict";
const path = require("path");
const P = require(path.join(process.env.USERPROFILE || "", ".claude/skills/codixel/core/pixel.js"));

const PAL = {
  k: [36, 26, 44], o: [246, 239, 217], 1: [214, 204, 184], 2: [150, 143, 142], 3: [88, 84, 108],
  w: [196, 140, 80], W: [112, 70, 52], r: [226, 108, 62], R: [150, 50, 58], t: [234, 198, 104], T: [166, 112, 60],
  g: [255, 214, 88], G: [190, 128, 46], l: [150, 210, 100], L: [74, 150, 72], m: [38, 88, 76],
  f: [255, 150, 44], F: [214, 70, 46], y: [255, 244, 164], a: [150, 216, 236], A: [62, 128, 180],
  p: [176, 126, 236], P: [90, 52, 150], c: [150, 240, 255], e: [130, 255, 170], E: [32, 150, 104],
  x: [64, 52, 86], X: [26, 20, 38], n: [255, 206, 96], s: [244, 236, 214], S: [178, 168, 156],
};
const NO_OUTLINE = new Set(["a", "A"]);

const G = (w, h = w) => Array.from({ length: h }, () => Array(w).fill("."));
const inb = (g, x, y) => y >= 0 && y < g.length && x >= 0 && x < g[0].length;
const set = (g, x, y, c) => inb(g, x, y) && (g[y][x] = c);
const fill = (g, x0, y0, x1, y1, c) => { for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) set(g, x, y, c); };
// Block lit from the left: the left ~55% gets the light char.
const wall = (g, x0, y0, x1, y1, L, D) => { const mid = x0 + Math.ceil((x1 - x0 + 1) * 0.55); for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) set(g, x, y, x < mid ? L : D); };
// Triangle widening one pixel per row each side from an apex spanning cx0..cx1.
const roof = (g, cx0, cx1, y0, y1, L, D) => { const mid = (cx0 + cx1) / 2; for (let i = 0; i <= y1 - y0; i++) for (let x = cx0 - i; x <= cx1 + i; x++) set(g, x, y0 + i, x <= mid ? L : D); };
// Triangle with a gentler slope (half-width grows by `slope` per row).
const tri = (g, cx, y0, y1, slope, L, D, base = 0) => { for (let y = y0; y <= y1; y++) { const hw = base + (y - y0) * slope; for (let x = Math.round(cx - hw); x <= Math.round(cx + hw); x++) set(g, x, y, x <= cx ? L : D); } };
const disc = (g, cx, cy, r, L, M, D) => { for (let y = Math.floor(cy - r); y <= Math.ceil(cy + r); y++) for (let x = Math.floor(cx - r); x <= Math.ceil(cx + r); x++) { const dx = x - cx, dy = y - cy; if (dx * dx + dy * dy > r * r + 0.5) continue; set(g, x, y, dx + dy < -r * 0.35 ? L : dy > r * 0.45 || dx > r * 0.5 ? D : M); } };
const crenel = (g, x0, x1, y, c) => { for (let x = x0; x <= x1; x += 2) set(g, x, y, c); };
const outline = (g) => { const o = g.map((r) => r.slice()); for (let y = 0; y < g.length; y++) for (let x = 0; x < g[0].length; x++) { if (g[y][x] !== ".") continue; if ([[1, 0], [-1, 0], [0, 1], [0, -1]].some(([dx, dy]) => { const v = inb(g, x + dx, y + dy) ? g[y + dy][x + dx] : "."; return v !== "." && v !== "k" && !NO_OUTLINE.has(v); })) o[y][x] = "k"; } return o; };
const rows = (g) => g.map((r) => r.join(""));
const frames = (make, n = 1) => Array.from({ length: n }, (_, i) => rows(outline(make(i))));

const S = {};

// ---- Settlements ---------------------------------------------------------------------------------
S.hamlet = frames((f) => {
  const g = G(16);
  roof(g, 5, 6, 6, 10, "t", "T");
  wall(g, 2, 11, 9, 14, "w", "W");
  fill(g, 5, 12, 6, 14, "X");
  set(g, 12, 14, "W"); set(g, 13, 14, "w"); set(g, 14, 14, "W");
  if (f === 0) { set(g, 13, 13, "y"); set(g, 12, 13, "f"); set(g, 14, 13, "f"); set(g, 13, 12, "f"); set(g, 13, 11, "F"); }
  else { set(g, 13, 13, "y"); set(g, 12, 13, "F"); set(g, 14, 13, "f"); set(g, 13, 12, "y"); set(g, 12, 12, "f"); set(g, 12, 11, "F"); }
  return g;
}, 2);

S.village = frames(() => {
  const g = G(16);
  roof(g, 10, 10, 3, 7, "r", "R");
  wall(g, 7, 8, 13, 11, "o", "1");
  set(g, 11, 9, "n"); set(g, 12, 9, "n");
  roof(g, 5, 5, 7, 10, "t", "T");
  wall(g, 3, 11, 8, 14, "o", "1");
  fill(g, 4, 12, 5, 14, "W");
  set(g, 7, 12, "n");
  return g;
});

S.town = frames((f) => {
  const g = G(16);
  roof(g, 5, 6, 5, 8, "r", "R");
  wall(g, 3, 9, 8, 9, "o", "1");
  wall(g, 10, 5, 13, 13, "1", "2");
  crenel(g, 10, 13, 4, "1");
  set(g, 11, 7, "X");
  fill(g, 11, 0, 11, 3, "W");
  if (f === 0) { set(g, 12, 0, "B"); set(g, 13, 0, "B"); set(g, 14, 0, "b"); set(g, 12, 1, "B"); set(g, 13, 1, "b"); }
  else { set(g, 12, 0, "B"); set(g, 13, 0, "B"); set(g, 12, 1, "B"); set(g, 13, 1, "b"); set(g, 14, 1, "b"); }
  wall(g, 1, 11, 14, 14, "1", "2");
  crenel(g, 1, 9, 10, "1");
  fill(g, 6, 12, 8, 14, "X");
  set(g, 7, 11, "X");
  return g;
}, 2);

const flag = (g, px, py, f, len = 3) => {
  fill(g, px, py, px, py + 4, "W");
  for (let i = 0; i < len; i++) { set(g, px + 1 + i, py + (f && i === len - 1 ? 1 : 0), i === len - 1 ? "b" : "B"); set(g, px + 1 + i, py + 1 + (f && i === len - 1 ? 1 : 0), i ? "b" : "B"); }
};

S.city_human = frames((f) => {
  const g = G(24);
  wall(g, 8, 9, 15, 21, "1", "2");
  crenel(g, 8, 15, 8, "1");
  set(g, 10, 12, "X"); set(g, 13, 12, "X");
  fill(g, 10, 17, 13, 21, "X"); set(g, 11, 16, "X"); set(g, 12, 16, "X");
  flag(g, 11, 3, f);
  for (const cx of [5, 18]) { wall(g, cx - 2, 6, cx + 2, 21, "1", "2"); roof(g, cx, cx, 2, 5, "r", "R"); set(g, cx, 10, "X"); set(g, cx, 15, "X"); }
  return g;
}, 2);

S.city_elf = frames((f) => {
  const g = G(24);
  disc(g, 5.5, 15, 4.2, "l", "L", "m");
  disc(g, 18, 15, 4.2, "l", "L", "m");
  wall(g, 5, 6, 6, 12, "o", "1"); set(g, 5, 5, "g"); set(g, 5, 4, "g");
  wall(g, 17, 7, 18, 12, "o", "1"); set(g, 17, 6, "g"); set(g, 17, 5, "g");
  wall(g, 10, 4, 13, 21, "o", "1");
  set(g, 11, 0, "g"); set(g, 11, 1, "g"); set(g, 12, 1, "G"); set(g, 11, 2, "g"); set(g, 12, 2, "G");
  fill(g, 10, 3, 11, 3, "g"); fill(g, 12, 3, 13, 3, "G");
  for (const y of [9, 15]) { fill(g, 10, y, 11, y, "g"); fill(g, 12, y, 13, y, "G"); }
  set(g, 11, 6 + f, "c"); set(g, 11, 12, "c");
  disc(g, 8.5, 19.5, 3, "l", "L", "m");
  disc(g, 15, 19.5, 3, "l", "L", "m");
  fill(g, 11, 19, 12, 21, "G");
  return g;
}, 2);

S.city_dwarf = frames((f) => {
  const g = G(24);
  tri(g, 11.5, 3, 21, 0.52, "2", "3", 0.5);
  tri(g, 11.5, 3, 6, 0.52, "o", "1", 0.5);
  for (const y of [11, 16]) for (let x = 0; x < 24; x++) if (g[y][x] === "2") g[y][x] = "1"; else if (g[y][x] === "3") g[y][x] = "2";
  fill(g, 10, 17, 13, 21, "G"); fill(g, 10, 17, 10, 21, "g"); fill(g, 11, 16, 12, 16, "G"); fill(g, 12, 18, 12, 21, "W");
  const glow = f ? "y" : "f";
  for (const [x, y] of [[7, 19], [16, 19], [9, 13], [14, 13]]) set(g, x, y, glow);
  return g;
}, 2);

S.city_dragonborn = frames((f) => {
  const g = G(24);
  wall(g, 7, 10, 16, 21, "x", "X");
  tri(g, 11.5, 4, 9, 0.55, "x", "X", 0.5);
  set(g, 9, 5, "1"); set(g, 8, 4, "o"); set(g, 14, 5, "1"); set(g, 15, 4, "o");
  for (const [x0, hx, d] of [[3, 3, -1], [17, 20, 1]]) { wall(g, x0, 8, x0 + 3, 21, "x", "X"); set(g, hx, 7, "1"); set(g, hx + d, 6, "1"); set(g, hx + d, 5, "o"); }
  fill(g, 7, 10, 11, 10, "g"); fill(g, 12, 10, 16, 10, "G");
  set(g, 11, 7, "F"); set(g, 12, 7, "F"); set(g, 4, 12, "F"); set(g, 19, 12, "F");
  fill(g, 10, 17, 13, 21, "X"); fill(g, 10, 16, 13, 16, "R");
  for (const bx of [8, 15]) { set(g, bx, 21, "G"); set(g, bx, 20, "G"); set(g, bx, 19, f ? "y" : "f"); set(g, bx, 18, f ? "F" : "y"); set(g, bx + (f ? 1 : -1), 17, "F"); }
  return g;
}, 2);

S.city_orc = frames((f) => {
  const g = G(24);
  fill(g, 11, 4, 12, 13, "W"); fill(g, 11, 4, 11, 13, "w");
  set(g, 10, 3, "o"); set(g, 9, 2, "o"); set(g, 13, 3, "o"); set(g, 14, 2, "o");
  set(g, 11, 6, f ? "y" : "F"); set(g, 12, 6, f ? "y" : "F"); fill(g, 11, 9, 12, 9, "R");
  const tops = [13, 12, 14, 12, 13, 14, 12, 13, 12];
  tops.forEach((top, i) => { const x = 3 + i * 2; if (x === 11) return; fill(g, x, top, x, 21, "w"); fill(g, x + 1, top, x + 1, 21, "W"); set(g, x, top - 1, "1"); });
  fill(g, 3, 16, 20, 16, "R");
  fill(g, 10, 17, 13, 21, "X");
  return g;
}, 2);

S.city_lich = frames((f) => {
  const g = G(24);
  for (const [cx, top] of [[5, 11], [18, 11]]) { wall(g, cx - 1, top, cx + 1, 21, "x", "X"); set(g, cx, top - 1, "x"); set(g, cx, top - 2, "x"); set(g, cx, top + 3, "e"); }
  wall(g, 9, 9, 14, 21, "x", "X");
  tri(g, 11.5, 4, 8, 0.6, "x", "X", 0.5);
  set(g, 11, 12, "e"); set(g, 12, 12, "E"); set(g, 11, 16, "e"); set(g, 12, 16, "E");
  fill(g, 10, 18, 13, 21, "X"); fill(g, 11, 19, 12, 21, "E");
  const fire = f ? [[11, 3, "e"], [12, 3, "e"], [11, 2, "c"], [12, 1, "E"], [11, 0, "E"]] : [[11, 3, "e"], [12, 3, "e"], [12, 2, "c"], [11, 1, "e"], [12, 0, "E"]];
  for (const [x, y, c] of fire) set(g, x, y, c);
  return g;
}, 2);

S.capital = frames((f) => {
  const g = G(24);
  for (const cx of [5, 18]) { wall(g, cx - 2, 9, cx + 2, 21, "1", "2"); roof(g, cx, cx, 5, 8, "r", "R"); set(g, cx, 12, "X"); flag(g, cx, 0, f, 2); }
  wall(g, 9, 6, 14, 21, "1", "2");
  fill(g, 9, 6, 11, 6, "g"); fill(g, 12, 6, 14, 6, "G");
  fill(g, 9, 13, 11, 13, "g"); fill(g, 12, 13, 14, 13, "G");
  fill(g, 9, 5, 11, 5, "g"); fill(g, 12, 5, 14, 5, "G");
  set(g, 9, 4, "g"); set(g, 11, 4, "g"); set(g, 12, 4, "G"); set(g, 14, 4, "G");
  set(g, 9, 3, "g"); set(g, 11, 3, "y"); set(g, 14, 3, "G");
  set(g, 11, 9, "X"); set(g, 12, 9, "X");
  fill(g, 10, 17, 13, 21, "X"); fill(g, 10, 16, 13, 16, "G"); set(g, 10, 16, "g");
  wall(g, 6, 18, 8, 21, "1", "2"); wall(g, 15, 18, 17, 21, "1", "2");
  return g;
}, 2);

S.ruin = frames(() => {
  const g = G(16);
  wall(g, 2, 8, 4, 14, "2", "3"); set(g, 2, 7, "2"); set(g, 3, 7, "2");
  fill(g, 5, 8, 6, 8, "2"); set(g, 7, 9, "3");
  wall(g, 10, 10, 12, 14, "2", "3"); set(g, 11, 9, "3");
  set(g, 2, 6, "L"); set(g, 3, 6, "l"); set(g, 5, 7, "L"); set(g, 10, 9, "L");
  set(g, 7, 14, "2"); set(g, 8, 14, "3"); set(g, 13, 14, "2"); set(g, 6, 14, "3");
  return g;
});

// ---- Moving entities -----------------------------------------------------------------------------
S.ship = frames((f) => {
  const g = G(16);
  fill(g, 7, 1, 7, 9, "W");
  for (let y = 3; y <= 8; y++) for (let x = 3; x <= 11; x++) { if (x === 7) continue; const edge = x === 3 || x === 11; if (edge && (y === 3 || y === 8)) continue; set(g, x, y, x > 8 || y === 8 ? "S" : "s"); }
  set(g, 8, 1, "B"); set(g, 9, 1 + f, "B"); set(g, 8, 2, "b");
  fill(g, 2, 10, 13, 10, "w"); fill(g, 3, 11, 12, 11, "W"); fill(g, 4, 12, 11, 12, "W");
  set(g, 2, 9, "w"); set(g, 13, 9, "w");
  for (const x of f ? [1, 5, 10, 14] : [0, 3, 8, 12]) set(g, x, 13, "a");
  for (const x of f ? [3, 12] : [1, 14]) set(g, x, 14, "A");
  return g;
}, 2);

S.caravan = frames((f) => {
  const g = G(16);
  for (let y = 5; y <= 9; y++) { const a = y === 5 ? 3 : y === 6 ? 2 : 1, b = y === 5 ? 8 : y === 6 ? 9 : 10; for (let x = a; x <= b; x++) set(g, x, y, x <= 5 && y < 9 ? "s" : "S"); }
  fill(g, 3, 6, 3, 9, "B"); fill(g, 8, 6, 8, 9, "b");
  fill(g, 0, 10, 11, 10, "w"); fill(g, 1, 11, 10, 11, "W");
  for (const cx of [2, 8]) { set(g, cx, 12, f ? "X" : "2"); set(g, cx + 1, 12, f ? "2" : "X"); set(g, cx, 13, f ? "2" : "X"); set(g, cx + 1, 13, f ? "X" : "2"); }
  fill(g, 12, 8, 14, 9, "T"); set(g, 12, 8, "t"); set(g, 14, 7, "T"); set(g, 15, 7, "T"); set(g, 14, 6, "T");
  set(g, 12, 10 + f, "T"); set(g, 14, 10 + (1 - f), "T"); set(g, 12, 11 - f, "T"); set(g, 14, 11 - (1 - f), "T");
  return g;
}, 2);

S.party = frames((f) => {
  const g = G(16);
  fill(g, 4, 1, 4, 14, "W");
  for (let y = 1; y <= 6; y++) for (let x = 5; x <= 10; x++) { const wave = f ? (x >= 8 ? 1 : 0) : x >= 9 ? -1 : 0; const yy = y + wave; if (x === 10 && y >= 3 && y <= 4) continue; set(g, x, yy, y >= 5 || x >= 9 ? "b" : "B"); }
  for (let y = 9; y <= 13; y++) { const hw = y <= 11 ? 2 : y === 12 ? 1 : 0; for (let x = 11 - hw; x <= 11 + hw; x++) set(g, x, y, x <= 11 ? "o" : "1"); }
  fill(g, 11, 9, 11, 12, "B"); fill(g, 9, 10, 13, 10, "B");
  return g;
}, 2);

S.dragon = frames((f) => {
  const g = G(16);
  fill(g, 4, 8, 10, 10, "r"); fill(g, 4, 10, 10, 10, "R"); fill(g, 5, 10, 9, 10, "g");
  fill(g, 11, 7, 12, 9, "r"); fill(g, 13, 6, 14, 7, "r"); set(g, 15, 7, "R"); set(g, 13, 5, "o");
  set(g, 13, 6, "y");
  fill(g, 1, 10, 3, 10, "r"); set(g, 0, 11, "R"); set(g, 2, 11, "R");
  if (f === 0) { for (let y = 2; y <= 7; y++) { const a = 9 - Math.floor((7 - y) * 0.7), b = 9; for (let x = a - 1; x <= b; x++) set(g, x, y, x === b ? "r" : "R"); } set(g, 9, 1, "r"); }
  else { for (let y = 11; y <= 13; y++) { const a = 6 - (y - 11), b = 10 - 2 * (y - 11); for (let x = a; x <= b; x++) set(g, x, y, x === b ? "r" : "R"); } fill(g, 6, 7, 9, 7, "R"); }
  set(g, 11, 11, "R"); if (!f) set(g, 6, 11, "R");
  return g;
}, 2);

S.battle = frames((f) => {
  const g = G(16);
  for (let i = 0; i <= 8; i++) { set(g, 3 + i, 11 - i, "o"); set(g, 12 - i, 11 - i, i === 8 ? "o" : "1"); }
  set(g, 2, 10, "G"); set(g, 4, 12, "G"); set(g, 13, 10, "G"); set(g, 11, 12, "G"); set(g, 2, 12, "W"); set(g, 13, 12, "W");
  const fl = f ? [[5, 14, "F"], [6, 13, "f"], [7, 14, "y"], [8, 12, "f"], [9, 14, "f"], [10, 13, "F"], [7, 13, "f"], [8, 13, "y"], [8, 14, "f"], [6, 14, "f"]]
               : [[5, 13, "F"], [6, 14, "f"], [7, 12, "f"], [7, 13, "y"], [8, 14, "y"], [9, 13, "f"], [10, 14, "F"], [8, 13, "f"], [7, 14, "f"], [9, 14, "f"]];
  for (const [x, y, c] of fl) set(g, x, y, c);
  return g;
}, 2);

// ---- Landmarks -----------------------------------------------------------------------------------
S.rift = frames((f) => {
  const g = G(16);
  for (let y = 0; y < 16; y++) for (let x = 0; x < 16; x++) {
    const dx = (x - 7.5) / 5.2, dy = (y - 7.5) / 6.4, d = Math.hypot(dx, dy);
    if (d > 1) continue;
    const a = Math.atan2(dy, dx) + d * 3.2 + f * Math.PI / 2;
    const arm = Math.cos(a * 2) > 0.2;
    set(g, x, y, d < 0.28 ? "X" : d > 0.82 ? "P" : arm ? "p" : "P");
  }
  for (const [x, y] of f ? [[2, 3], [13, 11]] : [[13, 3], [2, 12]]) set(g, x, y, "c");
  return g;
}, 2);

S.dungeon = frames((f) => {
  const g = G(16);
  tri(g, 7.5, 3, 14, 0.62, "2", "3", 0.6);
  for (let y = 9; y <= 14; y++) { const hw = y === 9 ? 1 : 2; for (let x = Math.round(7.5 - hw); x <= Math.round(7.5 + hw); x++) set(g, x, y, "X"); }
  fill(g, 7, 6, 8, 7, "o"); set(g, 7, 7, "X"); set(g, 8, 7, "X"); set(g, 8, 6, "1");
  set(g, 7, 12, f ? "y" : "F"); set(g, 8, 12, f ? "y" : "F");
  return g;
}, 2);

S.ancient_ruin = frames((f) => {
  const g = G(16);
  wall(g, 6, 3, 9, 13, "1", "2");
  set(g, 7, 2, "1"); set(g, 8, 2, "2"); set(g, 7, 1, "1");
  for (const [x, y] of [[7, 5], [8, 8], [7, 11]]) set(g, x, y, f ? "y" : "g");
  wall(g, 4, 14, 11, 14, "2", "3");
  return g;
}, 2);

S.arcane_tower = frames((f) => {
  const g = G(16);
  wall(g, 5, 7, 9, 14, "p", "P");
  roof(g, 7, 7, 4, 6, "P", "X");
  set(g, 7, 9, "c"); set(g, 7, 12, "c");
  const cy = f ? 1 : 0;
  set(g, 7, cy, "c"); set(g, 7, cy + 1, "c"); set(g, 8, cy + 1, "a"); set(g, 6, cy + 1, "c"); set(g, 7, cy + 2, "a");
  return g;
}, 2);

S.temple = frames(() => {
  const g = G(16);
  for (let y = 5; y <= 8; y++) { const hw = [2, 3, 4, 4][y - 5]; for (let x = 7 - hw; x <= 8 + hw; x++) set(g, x, y, x <= 7 ? "g" : "G"); }
  set(g, 7, 4, "g"); set(g, 7, 3, "g");
  wall(g, 3, 9, 12, 13, "o", "1");
  for (const x of [5, 8, 10]) fill(g, x, 10, x, 13, "x");
  wall(g, 2, 14, 13, 14, "1", "2");
  return g;
});

S.quest = frames(() => {
  const g = G(16);
  wall(g, 4, 3, 11, 12, "o", "1");
  fill(g, 3, 2, 12, 2, "t"); fill(g, 3, 13, 12, 13, "T"); set(g, 3, 2, "T"); set(g, 12, 13, "t");
  fill(g, 7, 5, 8, 8, "F"); fill(g, 7, 10, 8, 10, "F");
  return g;
});

// ---- Expansion: terrain scars, natural landmarks, planar FX, ship variants -------------------------
const NEW = [];
const add = (name, make, n = 1) => { S[name] = frames(make, n); NEW.push(name); };
const RIFT_APPROVED = S.rift;
const ellipse = (g, cx, cy, rx, ry, pick) => { for (let y = Math.floor(cy - ry); y <= Math.ceil(cy + ry); y++) for (let x = Math.floor(cx - rx); x <= Math.ceil(cx + rx); x++) { const dx = (x - cx) / rx, dy = (y - cy) / ry; if (dx * dx + dy * dy <= 1) set(g, x, y, pick(dx, dy, x, y)); } };
const swirl = (g, f, nFrames, cx, cy, rx, ry, rim, armA, armB, core) => {
  for (let y = 0; y < 16; y++) for (let x = 0; x < 16; x++) {
    const dx = (x - cx) / rx, dy = (y - cy) / ry, d = Math.hypot(dx, dy);
    if (d > 1) continue;
    const a = Math.atan2(dy, dx) + d * 3.2 + (f * Math.PI) / nFrames;
    set(g, x, y, d < 0.26 ? core : d > 0.8 ? rim : Math.cos(a * 2) > 0.2 ? armA : armB);
  }
};

// Battle / cataclysm scars (history landmarks)
add("scar_bonefield", () => {
  const g = G(16);
  ellipse(g, 7.5, 12.5, 7, 2.6, (dx, dy) => (dx + dy < -0.3 ? "2" : "3"));
  [[9, 5], [9, 6], [8, 7], [8, 8], [8, 9], [7, 10], [7, 11]].forEach(([x, y], i) => set(g, x, y, i < 4 ? "o" : "1"));
  fill(g, 8, 4, 10, 4, "G"); set(g, 8, 4, "g"); set(g, 9, 3, "W"); set(g, 9, 2, "g");
  ellipse(g, 4, 10.5, 2, 2, (dx, dy) => (dx + dy < 0 ? "r" : "R")); set(g, 4, 10, "g"); set(g, 3, 11, "X"); set(g, 4, 12, "X");
  fill(g, 11, 11, 12, 12, "o"); set(g, 12, 12, "1"); set(g, 11, 11, "X");
  return g;
});
add("scar_arcane_crater", (f) => {
  const g = G(16);
  ellipse(g, 7.5, 11.5, 7, 3.2, (dx, dy) => { const d = Math.hypot(dx, dy); return d > 0.72 ? (dy < 0 ? "2" : "3") : dx + dy < -0.2 ? "p" : "P"; });
  set(g, 5, 11, "c"); set(g, 9, 12, "c");
  for (const [x, y] of [[4, 5], [10, 3], [12, 7]]) { const yy = y + (f ? 1 : 0); set(g, x, yy, "c"); set(g, x, yy + 1, "p"); }
  return g;
}, 2);
add("scar_dragonscar", (f) => {
  const g = G(16);
  ellipse(g, 7.5, 10.5, 7, 4.2, (dx, dy) => (Math.hypot(dx, dy) > 0.78 ? "x" : "X"));
  const hot = f ? "f" : "F";
  for (const [x, y] of [[7, 10], [8, 10], [6, 9], [5, 8], [9, 11], [10, 12], [8, 9], [11, 9], [4, 11]]) set(g, x, y, hot);
  set(g, 7, 10, f ? "y" : "f"); set(g, 8, 10, "f");
  return g;
}, 2);
add("scar_hellfire_chasm", (f) => {
  const g = G(16);
  // Flat scorched ground patch, then a jagged fissure: dark core, glowing seam, red-lit lips, embers rising.
  ellipse(g, 7.5, 10.5, 7.4, 3.6, (dx, dy) => (dx + dy < -0.3 ? "2" : "3"));
  const path = [[1, 12], [4, 10], [6, 11], [9, 9], [11, 10], [14, 8]];
  for (let k = 1; k < path.length; k++) {
    const [x0, y0] = path[k - 1], [x1, y1] = path[k], n = Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0));
    for (let j = 0; j <= n; j++) { const x = Math.round(x0 + ((x1 - x0) * j) / n), y = Math.round(y0 + ((y1 - y0) * j) / n); set(g, x, y - 1, "R"); set(g, x, y, (x + f) % 3 === 0 ? "y" : "F"); set(g, x, y + 1, "X"); }
  }
  for (const [x, y] of f ? [[5, 7], [10, 5], [12, 6]] : [[4, 6], [9, 6], [13, 5]]) set(g, x, y, f ? "f" : "F");
  return g;
}, 2);
add("scar_ossuary", (f) => {
  const g = G(16);
  ellipse(g, 7.5, 12.5, 7, 2.8, (dx, dy) => (dx + dy < -0.2 ? "1" : "2"));
  for (const x0 of [3, 10]) { wall(g, x0, 7, x0 + 2, 11, "3", "x"); set(g, x0 + 1, 6, "3"); }
  for (const [x, y] of [[6, 11], [8, 12], [7, 10]]) set(g, x, y, "o");
  const fire = f ? [[4, 5, "e"], [4, 4, "E"], [11, 5, "e"], [11, 3, "e"], [11, 4, "E"]] : [[4, 5, "e"], [4, 3, "e"], [4, 4, "E"], [11, 5, "e"], [11, 4, "E"]];
  for (const [x, y, c] of fire) set(g, x, y, c);
  return g;
}, 2);
add("scar_monument", () => {
  const g = G(16);
  wall(g, 3, 4, 6, 13, "1", "2"); fill(g, 3, 7, 4, 7, "g"); fill(g, 5, 7, 6, 7, "G"); set(g, 6, 3, "1"); set(g, 5, 3, "1");
  wall(g, 9, 6, 12, 13, "1", "2"); fill(g, 9, 9, 10, 9, "g"); fill(g, 11, 9, 12, 9, "G"); set(g, 9, 5, "2");
  fill(g, 2, 14, 13, 14, "3"); set(g, 7, 13, "2"); set(g, 8, 13, "3"); set(g, 14, 13, "2");
  return g;
});

// Natural primordial landmarks
add("lm_peak", (f) => {
  const g = G(16);
  tri(g, 7.5, 2, 14, 0.58, "2", "3", 0.3);
  tri(g, 7.5, 2, 5, 0.58, "o", "1", 0.3);
  set(g, 7, 0, f ? "y" : "."); set(g, 8, 1, f ? "." : "y");
  return g;
}, 2);
add("lm_grove", (f) => {
  const g = G(16);
  fill(g, 6, 9, 9, 14, "W"); fill(g, 6, 9, 7, 14, "w"); set(g, 5, 14, "W"); set(g, 10, 14, "W");
  disc(g, 7.5, 6, 5.6, "l", "L", "m");
  for (const [x, y] of f ? [[2, 4], [12, 9], [9, 2]] : [[13, 4], [3, 10], [5, 1]]) set(g, x, y, "y");
  return g;
}, 2);
add("lm_abyss", (f) => {
  const g = G(16);
  ellipse(g, 7.5, 9.5, 7, 5.5, (dx, dy) => (dx + dy < -0.3 ? "2" : "3"));
  ellipse(g, 7.5, 10.5, 4, 3.2, (dx, dy) => (Math.hypot(dx, dy) > 0.75 ? "x" : "X"));
  for (const [x, y, c] of [[2, 8, "c"], [13, 10, "p"], [4, 5, "p"], [11, 5, "c"]]) set(g, x, y, c);
  set(g, 7, 11, f ? "c" : "p"); set(g, 9, 10, f ? "p" : "c");
  return g;
}, 2);
add("lm_coast", (f) => {
  const g = G(16);
  wall(g, 2, 4, 5, 12, "1", "2"); wall(g, 10, 5, 13, 12, "1", "2");
  fill(g, 2, 3, 13, 4, "1"); fill(g, 9, 3, 13, 4, "2"); set(g, 2, 3, "1");
  for (let x = 0; x < 16; x++) for (let y = 12; y < 15; y++) set(g, x, y, y === 12 ? "a" : "A");
  for (const x of f ? [1, 7, 12] : [4, 9, 14]) set(g, x, 12, "o");
  return g;
}, 2);
add("lm_frost", (f) => {
  const g = G(16);
  for (const [cx, top, hw] of [[7.5, 1, 2.2], [3.5, 6, 1.6], [11.5, 5, 1.8]]) for (let y = top; y <= 14; y++) { const w = Math.min(hw, (y - top) * 0.6 + 0.3); for (let x = Math.round(cx - w); x <= Math.round(cx + w); x++) set(g, x, y, x <= cx ? (y < top + 2 ? "o" : "c") : "a"); }
  fill(g, 1, 14, 14, 14, "A");
  set(g, 7, 1, f ? "o" : "c"); set(g, f ? 5 : 10, 3, "o");
  return g;
}, 2);

// Planar FX
S.rift = frames((f) => {
  const g = G(16);
  swirl(g, f, 4, 7.5, 7.5, 5.4, 6.6, "R", "p", "P", "X");
  for (let y = 0; y < 16; y++) for (let x = 0; x < 16; x++) { const d = Math.hypot((x - 7.5) / 5.4, (y - 7.5) / 6.6); if (d > 0.8 && d <= 1 && (x + y + f) % 4 === 0) set(g, x, y, "F"); }
  const sparks = [[[13, 2], [2, 13]], [[14, 7], [1, 8]], [[13, 13], [2, 2]], [[8, 15], [7, 0]]][f];
  for (const [x, y] of sparks) set(g, x, y, f % 2 ? "c" : "f");
  return g;
}, 4);
NEW.push("rift");
add("celestial_host", (f) => {
  const g = G(16);
  // Wings first (behind): two big feathered fans from the shoulders, raised in frame 1, swept down in frame 2.
  const wing = (side) => {
    const sx = side < 0 ? 6 : 9;
    for (let y = 0; y < 16; y++) for (let x = 0; x < 16; x++) {
      const dx = (x - sx) * side, dy = y - 6;
      if (dx < 1 || dx > 6) continue;
      const up = f === 0 ? -dx * 0.75 : dx * 0.15;
      if (dy < up - 1.2 || dy > up + 2.2 - dx * 0.1) continue;
      set(g, x, y, (dy - up) > 1 ? "S" : side < 0 ? "o" : "1");
    }
  };
  wing(-1); wing(1);
  for (let y = 6; y <= 13; y++) { const hw = Math.floor((y - 6) / 3) + 1; for (let x = 8 - hw; x <= 7 + hw; x++) set(g, x, y, x < 8 ? "o" : "1"); }
  fill(g, 7, 9, 8, 9, "g");
  fill(g, 7, 3, 8, 4, "y"); set(g, 8, 4, "t");
  fill(g, 6, 1, 9, 1, "g"); set(g, 6, 1, "y");
  return g;
}, 2);
add("vortex_wild", (f) => {
  const g = G(16);
  swirl(g, f, 2, 7.5, 7.5, 6, 6, "P", "p", "g", "y");
  for (const [x, y] of f ? [[1, 3], [14, 12]] : [[14, 3], [1, 12]]) set(g, x, y, "g");
  return g;
}, 2);
add("vortex_dead", (f) => {
  const g = G(16);
  ellipse(g, 7.5, 7.5, 6.2, 6.2, (dx, dy) => { const d = Math.hypot(dx, dy); return d < 0.55 ? "X" : d > 0.85 ? "3" : dx + dy < 0 ? "a" : "A"; });
  for (const [x, y] of [[4, 6], [5, 5], [10, 9], [11, 10], [9, 4]]) set(g, x, y, "X");
  set(g, f ? 4 : 11, f ? 4 : 5, "o");
  return g;
}, 2);

// Ship variants
add("ship_war", (f) => {
  const g = G(16);
  fill(g, 7, 1, 7, 9, "W");
  for (let y = 3; y <= 8; y++) for (let x = 3; x <= 11; x++) { if (x === 7) continue; if ((x === 3 || x === 11) && (y === 3 || y === 8)) continue; set(g, x, y, y === 5 || y === 6 ? (x > 8 ? "b" : "B") : x > 8 || y === 8 ? "S" : "s"); }
  set(g, 8, 1, "B"); set(g, 9, 1 + f, "B"); set(g, 8, 2, "b");
  fill(g, 1, 10, 13, 10, "x"); fill(g, 2, 11, 12, 11, "X"); fill(g, 3, 12, 11, 12, "X");
  for (const x of [3, 6, 9]) set(g, x, 10, "g");
  set(g, 14, 10, "3"); set(g, 15, 11, "3"); set(g, 1, 9, "x");
  for (const x of f ? [1, 5, 10, 14] : [0, 3, 8, 12]) set(g, x, 13, "a");
  return g;
}, 2);
add("ship_corsair", (f) => {
  const g = G(16);
  fill(g, 7, 1, 7, 9, "W");
  for (let y = 3; y <= 8; y++) for (let x = 3; x <= 11; x++) { if (x === 7) continue; if ((x === 3 || x === 11) && (y === 3 || y === 8)) continue; set(g, x, y, x > 8 || y === 8 ? "X" : "x"); }
  fill(g, 4, 4, 5, 5, "o"); set(g, 4, 5, "X"); set(g, 5, 6, "o"); set(g, 4, 6, "o");
  set(g, 8, 1, "r"); set(g, 9, 1 + f, "r"); set(g, 8, 2, "R");
  fill(g, 2, 10, 13, 10, "W"); fill(g, 3, 11, 12, 11, "X"); fill(g, 4, 12, 11, 12, "X");
  set(g, 2, 9, "W"); set(g, 13, 9, "W");
  for (const x of f ? [1, 5, 10, 14] : [0, 3, 8, 12]) set(g, x, 13, "a");
  return g;
}, 2);

module.exports = { S, PAL, NEW };

if (require.main === module) {
  const EMIT = process.argv.includes("--emit");
  const toBuf = (grid, banner) => {
    const dark = [banner[0] * 0.55, banner[1] * 0.55, banner[2] * 0.62 + 10];
    const b = new P.Buf(grid[0].length, grid.length);
    grid.forEach((row, y) => [...row].forEach((ch, x) => { if (ch === ".") return; b.pset(x, y, ch === "B" ? banner : ch === "b" ? dark : PAL[ch]); }));
    return b;
  };
  const BANNERS = [[70, 120, 220], [214, 64, 64], [72, 176, 96]];
  const names = Object.keys(S);
  // Preview of this expansion: every frame of every new sprite, the approved rift next to the upgrade.
  const items = [];
  RIFT_APPROVED.forEach((fr, i) => items.push({ buf: toBuf(fr, BANNERS[0]), label: `rift approved ${i + 1}`, scale: 6 }));
  for (const n of NEW) S[n].forEach((fr, i) => items.push({ buf: toBuf(fr, BANNERS[0]), label: `${n.replace(/_/g, "-")}${S[n].length > 1 ? " " + (i + 1) : ""}`, scale: 6 }));
  // 1x scene: new sprites on grass among approved ones (city, village, dungeon) and ships on the sea; then at 3x.
  const scene = new P.Buf(300, 44);
  scene.rect(0, 0, 300, 44, [98, 170, 84]);
  scene.rect(232, 0, 300, 44, [60, 140, 190]);
  scene.rect(228, 0, 232, 44, [232, 210, 150]);
  const land = ["city_human", ...NEW.filter((n) => !n.startsWith("ship")), "village", "dungeon"];
  land.forEach((n, i) => scene.sprite(toBuf(S[n][0], BANNERS[i % 3]), 4 + Math.floor(i / 2) * 22, i % 2 ? 24 : 2));
  ["ship", "ship_war", "ship_corsair"].forEach((n, i) => scene.sprite(toBuf(S[n][0], BANNERS[1]), 236 + i * 20, i % 2 ? 24 : 6));
  const scenes = P.sheet([{ buf: scene, label: "1x on terrain", scale: 1 }, { buf: scene, label: "same at 3x", scale: 3 }], { cols: 1 });
  P.save(P.sheet([P.sheet(items, { cols: 10 }), scenes], { cols: 1, scale: 1 }), path.join(__dirname, "atlas.png"));
  // Animation GIF: the animated new sprites, 4 steps so the 4-frame rift completes one turn.
  const anim = NEW.filter((n) => S[n].length > 1);
  const gifFrames = [0, 1, 2, 3].map((fi) => {
    const b = new P.Buf(anim.length * 20, 20); b.rect(0, 0, b.w, b.h, [98, 170, 84]);
    anim.forEach((n, i) => b.sprite(toBuf(S[n][fi % S[n].length], BANNERS[0]), i * 20 + 2, 2));
    return b.scaled(3);
  });
  require("fs").writeFileSync(path.join(__dirname, "atlas.gif"), P.gif(gifFrames, { delay: 350 }));
  if (!EMIT) { console.log("preview only (new sprites:", NEW.length, ") - run with --emit to write web/src/map/pixelSpritesData.ts"); return; }
  // The web app's copy of the grids.
  const pal = Object.entries(PAL).map(([k, v]) => `  ${/^\d/.test(k) ? JSON.stringify(k) : k}: [${v.join(", ")}],`).join("\n");
  const spr = Object.entries(S).map(([n, fs]) => `  ${n}: [\n${fs.map((f) => `    [\n${f.map((r) => `      ${JSON.stringify(r)},`).join("\n")}\n    ],`).join("\n")}\n  ],`).join("\n");
  require("fs").writeFileSync(path.join(__dirname, "../web/src/map/pixelSpritesData.ts"),
    `// GENERATED by art-preview/sprites.js (node art-preview/sprites.js). Edit the sprites there, not here.\n` +
    `// One char per pixel: "." is clear, "B"/"b" take the faction banner colour, other chars come from PAL.\n\n` +
    `export const PAL: Record<string, [number, number, number]> = {\n${pal}\n};\n\n` +
    `export const SPRITES = {\n${spr}\n} satisfies Record<string, string[][]>;\n`);
  console.log("emitted sprites:", names.length);
}
