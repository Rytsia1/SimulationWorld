// Race portraits, 32x32 busts drawn in code. Run: node art-preview/portraits.js -> art-preview/portraits.png
"use strict";
const path = require("path");
const P = require(path.join(process.env.USERPROFILE || "", ".claude/skills/codixel/core/pixel.js"));

const S = 30; // drawn at 30x30, the outline brings it to 32x32
const OUTLINE = [34, 24, 40];

// Ramps dark -> light, hue-shifted (P.hueRamp: darks lean blue, lights lean yellow).
const R = (hue, sat, l0, l1, n = 4, shift = 30) => P.hueRamp(n, { hue, sat, light: [l0, l1], shift });

// ---- Shapes: mask + a bounding ellipse that gives each pixel a pseudo-normal for lighting ----------
const ell = (cx, cy, rx, ry) => ({ cx, cy, rx, ry, in: (x, y) => ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1 });
function poly(pts) {
  const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
  const cx = (Math.min(...xs) + Math.max(...xs)) / 2, cy = (Math.min(...ys) + Math.max(...ys)) / 2;
  const inside = (x, y) => { let c = false; for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) { const [xi, yi] = pts[i], [xj, yj] = pts[j]; if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) c = !c; } return c; };
  return { cx, cy, rx: (Math.max(...xs) - Math.min(...xs)) / 2 || 1, ry: (Math.max(...ys) - Math.min(...ys)) / 2 || 1, in: (x, y) => inside(x + 0.5, y + 0.5) };
}
const rect = (x0, y0, x1, y1) => ({ cx: (x0 + x1 + 1) / 2, cy: (y0 + y1 + 1) / 2, rx: (x1 - x0 + 1) / 2, ry: (y1 - y0 + 1) / 2, in: (x, y) => x >= x0 && x <= x1 && y >= y0 && y <= y1 });
const and = (a, f) => ({ ...a, in: (x, y) => a.in(x, y) && f(x, y) });

/** Fill a shape with its ramp, lit from the top left; `bias` shifts the whole part lighter or darker. */
function fill(b, shape, ramp, bias = 0) {
  for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) {
    if (!shape.in(x, y)) continue;
    const nx = (x + 0.5 - shape.cx) / shape.rx, ny = (y + 0.5 - shape.cy) / shape.ry, r = Math.hypot(nx, ny);
    // Light from the top left. The centre stays one tone; shadow is a crescent hugging the far (lower-right) edge
    // and a small lit rim sits on the near edge, so shading follows the round form instead of cutting across it.
    const lam = -0.55 * nx - 0.7 * ny;
    const v = 0.62 + 0.12 * lam - 0.6 * Math.max(0, r - 0.6) * Math.max(0, 0.2 - lam) + 0.25 * Math.max(0, r - 0.5) * Math.max(0, lam - 0.3) + bias;
    b.pset(x, y, ramp[P.band(v, ramp.length, x, y, 0.3)]);
  }
}
const dot = (b, pts, c) => pts.forEach(([x, y]) => b.pset(x, y, c));

// Shared face: eyes looking slightly right, brows, nose shade, mouth.
function face(b, skin, brow, eye = [40, 30, 48], opts = {}) {
  const white = opts.white ?? [236, 232, 220];
  if (!opts.noWhites) dot(b, [[11, 13], [18, 13]], white);
  dot(b, [[12, 13], [19, 13]], eye);
  if (brow) dot(b, [[11, 11], [12, 11], [18, 11], [19, 11]], brow);
  dot(b, [[16, 16]], skin[0]);
  dot(b, [[14, 18], [15, 18], [16, 18]], skin[0]);
}

// ---- Portraits ---------------------------------------------------------------------------------
const PORTRAITS = {
  human() {
    const b = new P.Buf(S, S), skin = R(24, 0.5, 0.32, 0.78), hair = R(28, 0.45, 0.14, 0.42), cloth = R(222, 0.5, 0.18, 0.55), gold = R(44, 0.75, 0.35, 0.72);
    fill(b, and(ell(15, 32, 13, 10), (x, y) => y >= 21), cloth);
    fill(b, rect(12, 18, 17, 22), skin, -0.25);
    fill(b, ell(15, 12.5, 6, 7.3), skin);
    fill(b, and(ell(15, 11, 7, 7.2), (x, y) => y < 9 || ((x < 10 || x > 20) && y < 15)), hair);
    fill(b, and(ell(15, 32, 13, 10), (x, y) => y === 22 || (x >= 14 && x <= 16 && y > 22)), gold, 0.1);
    face(b, skin, hair[0]);
    return b;
  },
  elf() {
    const b = new P.Buf(S, S), skin = R(30, 0.42, 0.42, 0.86), hair = R(48, 0.6, 0.3, 0.8), cloth = R(140, 0.42, 0.16, 0.5), silver = R(210, 0.12, 0.45, 0.92);
    fill(b, and(ell(15, 32, 13, 10), (x, y) => y >= 21), cloth);
    fill(b, and(ell(15, 15, 8.5, 13), (x, y) => y >= 8 && y <= 27 && (x < 10 || x > 20)), hair);
    fill(b, rect(12, 18, 17, 22), skin, -0.25);
    fill(b, poly([[10, 11], [4, 7], [5, 10], [10, 15]]), skin, 0.05);
    fill(b, poly([[20, 11], [26, 7], [25, 10], [20, 15]]), skin, -0.1);
    fill(b, ell(15, 12.5, 5.6, 7.3), skin);
    fill(b, and(ell(15, 10.5, 6.6, 6.5), (x, y) => y < 9), hair);
    fill(b, rect(9, 8, 21, 8), silver);
    dot(b, [[15, 8]], [120, 230, 170]);
    face(b, skin, hair[1], [46, 110, 90]);
    return b;
  },
  dwarf() {
    const b = new P.Buf(S, S), skin = R(16, 0.5, 0.32, 0.76), beard = R(22, 0.62, 0.2, 0.58), iron = R(220, 0.12, 0.2, 0.7), armor = R(30, 0.35, 0.16, 0.48);
    fill(b, and(ell(15, 32, 14, 10), (x, y) => y >= 21), armor);
    fill(b, ell(15, 13, 6.8, 7), skin);
    fill(b, poly([[8, 14], [22, 14], [23, 21], [19, 27], [15, 29], [11, 27], [7, 21]]), beard);
    fill(b, and(ell(15, 9.5, 7.6, 6.5), (x, y) => y < 10), iron);
    fill(b, rect(7, 9, 23, 9), iron, -0.1);
    fill(b, rect(14, 9, 16, 15), iron, 0.15);
    fill(b, ell(15, 17.6, 3.8, 1.4), beard, 0.2);
    face(b, skin, beard[0]);
    dot(b, [[14, 18], [15, 18], [16, 18]], beard[0]);
    dot(b, [[12, 22], [15, 24], [18, 22]], beard[0]);
    return b;
  },
  dragonborn() {
    const b = new P.Buf(S, S), scale = R(10, 0.55, 0.22, 0.6), belly = R(36, 0.55, 0.42, 0.78), horn = R(40, 0.25, 0.4, 0.9), armor = R(215, 0.2, 0.14, 0.42);
    fill(b, and(ell(15, 32, 14, 10), (x, y) => y >= 21), armor);
    fill(b, rect(11, 17, 18, 22), scale, -0.2);
    fill(b, poly([[9, 9], [4, 3], [6, 9], [9, 12]]), horn);
    fill(b, poly([[21, 9], [26, 3], [24, 9], [21, 12]]), horn, -0.1);
    fill(b, ell(15, 11.5, 6.4, 6.6), scale);
    fill(b, ell(15, 16.5, 5, 3.6), scale, 0.05);
    fill(b, and(ell(15, 17.5, 4, 2.4), (x, y) => y >= 17), belly);
    dot(b, [[11, 12], [19, 12]], [255, 214, 80]);
    dot(b, [[12, 12], [18, 12]], [255, 214, 80]);
    dot(b, [[12, 12], [19, 12]], [40, 20, 30]);
    dot(b, [[10, 10], [11, 10], [12, 10], [18, 10], [19, 10], [20, 10]], scale[0]);
    dot(b, [[14, 15], [16, 15]], scale[0]);
    dot(b, [[11, 18], [12, 18], [13, 19], [14, 19], [15, 19], [16, 19], [17, 19], [18, 18], [19, 18]], scale[0]);
    return b;
  },
  halfling() {
    const b = new P.Buf(S, S), skin = R(22, 0.55, 0.36, 0.8), hair = R(26, 0.5, 0.16, 0.46), shirt = R(40, 0.2, 0.55, 0.9), vest = R(110, 0.4, 0.18, 0.5);
    fill(b, and(ell(15, 33, 12, 10), (x, y) => y >= 22), shirt);
    fill(b, and(ell(15, 33, 12, 10), (x, y) => y >= 22 && (x < 13 || x > 17)), vest);
    fill(b, rect(13, 20, 17, 23), skin, -0.25);
    fill(b, ell(15, 14.5, 6.3, 6.6), skin);
    for (const [cx, cy, r] of [[9.5, 11, 2.2], [11.5, 8.5, 2.3], [14.5, 7.4, 2.4], [17.8, 7.8, 2.3], [20.5, 10, 2.2], [21, 13.2, 1.8], [9, 14, 1.8]]) fill(b, ell(cx, cy, r, r), hair);
    face(b, skin, null);
    dot(b, [[11, 15], [12, 15]], [232, 136, 118]);
    dot(b, [[18, 15], [19, 15]], [232, 136, 118]);
    dot(b, [[11, 13], [18, 13]], [236, 232, 220]);
    dot(b, [[12, 13], [19, 13]], [40, 30, 48]);
    dot(b, [[14, 18], [16, 18]], skin[1]);
    return b;
  },
  tiefling() {
    const b = new P.Buf(S, S), skin = R(342, 0.48, 0.28, 0.66), hair = R(270, 0.25, 0.08, 0.3), horn = R(10, 0.18, 0.14, 0.5), robe = R(352, 0.55, 0.16, 0.46), gold = R(44, 0.75, 0.35, 0.72);
    fill(b, and(ell(15, 32, 13, 10), (x, y) => y >= 21), robe);
    fill(b, and(ell(15, 32, 13, 10), (x, y) => y === 21), gold);
    fill(b, and(ell(15, 15, 8, 12), (x, y) => y >= 9 && y <= 24 && (x < 10 || x > 20)), hair);
    fill(b, rect(12, 18, 17, 22), skin, -0.25);
    fill(b, ell(15, 12.5, 5.8, 7.3), skin);
    fill(b, and(ell(15, 10.5, 6.8, 6.4), (x, y) => y < 9), hair);
    fill(b, poly([[10, 6], [6, 1], [4, 4], [6, 7], [8, 9]]), horn);
    fill(b, poly([[20, 6], [24, 1], [26, 4], [24, 7], [22, 9]]), horn, -0.1);
    face(b, skin, hair[0], [255, 200, 70], { white: [255, 200, 70] });
    dot(b, [[11, 13], [12, 13], [18, 13], [19, 13]], [255, 196, 72]);
    return b;
  },
  lich() {
    const b = new P.Buf(S, S), bone = R(48, 0.18, 0.42, 0.9), hood = R(272, 0.3, 0.07, 0.3), gold = R(44, 0.75, 0.35, 0.72);
    fill(b, and(ell(15, 32, 14, 11), (x, y) => y >= 20), hood);
    fill(b, ell(15, 13, 8.6, 10.5), hood, -0.1);
    fill(b, ell(15, 12.5, 5.6, 6.4), bone);
    fill(b, rect(12, 18, 18, 20), bone, -0.1);
    fill(b, rect(9, 5, 21, 6), gold);
    dot(b, [[9, 4], [12, 4], [15, 3], [18, 4], [21, 4], [15, 4]], gold[2]);
    dot(b, [[15, 5]], [120, 255, 160]);
    dot(b, [[11, 12], [12, 12], [11, 13], [12, 13], [18, 12], [19, 12], [18, 13], [19, 13]], [26, 18, 34]);
    dot(b, [[12, 12], [18, 12]], [130, 255, 170]);
    dot(b, [[15, 15], [15, 16]], [26, 18, 34]);
    dot(b, [[13, 19], [15, 19], [17, 19]], [26, 18, 34]);
    return b;
  },
};


// ---- Expansion: planar, supernatural and more mortal races ------------------------------------------
const NEW = ["aasimar", "orc", "demon", "devil", "angel", "ascended", "vampire", "lycan"];
/** A thin elliptical ring (halo). */
const ring = (b, cx, cy, rx, ry, ramp) => {
  for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) {
    const r = Math.hypot((x + 0.5 - cx) / rx, (y + 0.5 - cy) / ry);
    if (r > 0.6 && r <= 1.05) b.pset(x, y, ramp[y + 0.5 < cy ? 3 : 2]);
  }
};
Object.assign(PORTRAITS, {
  aasimar() {
    const b = new P.Buf(S, S), skin = R(32, 0.42, 0.46, 0.88), hair = R(46, 0.32, 0.55, 0.93), robe = R(44, 0.22, 0.62, 0.94), gold = R(44, 0.75, 0.4, 0.78);
    fill(b, and(ell(15, 32, 13, 10), (x, y) => y >= 21), robe);
    fill(b, and(ell(15, 32, 13, 10), (x, y) => y === 21 || (x >= 14 && x <= 16 && y > 21)), gold);
    fill(b, and(ell(15, 15, 8, 12), (x, y) => y >= 9 && y <= 24 && (x < 10 || x > 20)), hair);
    fill(b, rect(12, 18, 17, 22), skin, -0.25);
    fill(b, ell(15, 12.5, 5.8, 7.3), skin);
    fill(b, and(ell(15, 10.5, 6.8, 6.4), (x, y) => y < 9), hair);
    ring(b, 15, 2.5, 6.5, 2.3, gold);
    face(b, skin, hair[1], [120, 220, 255], { white: [210, 245, 255] });
    return b;
  },
  orc() {
    const b = new P.Buf(S, S), skin = R(92, 0.4, 0.28, 0.6), hair = R(260, 0.18, 0.07, 0.24), iron = R(220, 0.12, 0.24, 0.62), leather = R(28, 0.4, 0.18, 0.44);
    fill(b, and(ell(15, 32, 14.5, 10.5), (x, y) => y >= 21), leather);
    for (const cx of [4, 26]) fill(b, ell(cx, 23, 4.2, 3), iron);
    fill(b, rect(11, 18, 18, 22), skin, -0.25);
    fill(b, ell(15, 12.5, 6.6, 7), skin);
    fill(b, ell(15, 16.6, 6.4, 3.4), skin, -0.05);
    fill(b, and(ell(15, 9.5, 6.8, 5), (x, y) => y < 8), hair);
    fill(b, ell(15, 3, 2, 2), hair);
    face(b, skin, hair[0], [250, 200, 60], { noWhites: true });
    dot(b, [[11, 13], [18, 13]], [70, 40, 30]);
    dot(b, [[10, 11], [11, 11], [12, 11], [13, 11], [17, 11], [18, 11], [19, 11], [20, 11]], skin[0]);
    dot(b, [[12, 17], [12, 18], [18, 17], [18, 18]], [236, 228, 200]);
    dot(b, [[13, 18], [14, 18], [15, 18], [16, 18], [17, 18]], skin[0]);
    return b;
  },
  demon() {
    const b = new P.Buf(S, S), skin = R(5, 0.55, 0.16, 0.48), horn = R(25, 0.14, 0.1, 0.46), armor = R(350, 0.28, 0.07, 0.28);
    fill(b, and(ell(15, 32, 14.5, 10.5), (x, y) => y >= 21), armor);
    fill(b, poly([[2, 23], [0, 17], [6, 21]]), horn, -0.1); fill(b, poly([[28, 23], [30, 17], [24, 21]]), horn, -0.1);
    fill(b, poly([[11, 8], [4, 6], [1, 0], [4, 1], [7, 4], [11, 5]]), horn);
    fill(b, poly([[19, 8], [23, 4], [27, 1], [27, 4], [24, 8], [20, 10]]), horn, -0.1);
    fill(b, rect(12, 18, 17, 22), skin, -0.25);
    fill(b, ell(15, 12.5, 6, 7.3), skin);
    face(b, skin, skin[0], [255, 214, 70], { white: [255, 214, 70] });
    dot(b, [[11, 13], [12, 13], [18, 13], [19, 13]], [255, 210, 64]);
    dot(b, [[13, 8], [14, 9], [16, 10], [10, 16], [19, 17]], [255, 120, 40]);
    dot(b, [[14, 18], [16, 18]], [240, 232, 210]);
    return b;
  },
  devil() {
    const b = new P.Buf(S, S), skin = R(355, 0.5, 0.28, 0.6), hair = R(260, 0.2, 0.06, 0.22), horn = R(30, 0.12, 0.12, 0.5), collar = R(262, 0.25, 0.07, 0.28), gold = R(44, 0.75, 0.35, 0.72);
    fill(b, and(ell(15, 32, 13, 10), (x, y) => y >= 21), collar);
    fill(b, poly([[6, 21], [8, 14], [11, 20]]), collar, 0.05); fill(b, poly([[24, 21], [22, 14], [19, 20]]), collar);
    fill(b, and(ell(15, 32, 13, 10), (x, y) => y === 21), gold);
    fill(b, rect(12, 18, 17, 22), skin, -0.25);
    fill(b, ell(15, 12.5, 5.7, 7.3), skin);
    fill(b, and(ell(15, 10, 6.6, 6.2), (x, y) => y < 8 || (y < 9 && Math.abs(x - 15) > 1)), hair);
    fill(b, poly([[10, 8], [7, 3], [4, 1], [6, 1], [10, 4], [11, 7]]), horn); fill(b, poly([[20, 8], [23, 3], [26, 1], [24, 1], [20, 4], [19, 7]]), horn, -0.1);
    face(b, skin, hair[0], [255, 140, 40], { white: [255, 220, 150] });
    dot(b, [[14, 19], [15, 19], [16, 19], [15, 20]], hair[1]);
    return b;
  },
  angel() {
    const b = new P.Buf(S, S), skin = R(30, 0.4, 0.5, 0.88), hair = R(46, 0.55, 0.45, 0.85), armor = R(44, 0.5, 0.38, 0.86), feather = R(212, 0.14, 0.68, 0.98), gold = R(44, 0.8, 0.45, 0.82);
    fill(b, poly([[1, 13], [6, 17], [7, 26], [2, 24]]), feather); fill(b, poly([[29, 13], [24, 17], [23, 26], [28, 24]]), feather, -0.1);
    fill(b, and(ell(15, 32, 13, 10), (x, y) => y >= 21), armor);
    fill(b, and(ell(15, 26, 4, 3), (x, y) => y >= 23), armor, 0.2);
    fill(b, rect(12, 18, 17, 22), skin, -0.25);
    fill(b, ell(15, 12.5, 5.7, 7.3), skin);
    fill(b, and(ell(15, 10.5, 6.8, 6.4), (x, y) => y < 9 || ((x < 10 || x > 20) && y < 17)), hair);
    ring(b, 15, 2.5, 6.5, 2.3, gold);
    face(b, skin, hair[1], [90, 170, 255]);
    return b;
  },
  ascended() {
    const b = new P.Buf(S, S), skin = R(205, 0.32, 0.6, 0.93), robe = R(250, 0.45, 0.14, 0.5), gold = R(44, 0.78, 0.42, 0.8), light = R(55, 0.6, 0.7, 0.97);
    fill(b, and(ell(15, 32, 13, 10), (x, y) => y >= 21), robe);
    fill(b, and(ell(15, 32, 13, 10), (x, y) => y === 21 || y === 24), gold);
    fill(b, rect(12, 18, 17, 22), skin, -0.2);
    fill(b, ell(15, 12.5, 5.8, 7.3), skin);
    for (const [x0, top] of [[9, 5], [12, 2], [15, 1], [18, 2], [21, 5]]) fill(b, poly([[x0 - 1.5, 8], [x0, top], [x0 + 1.5, 8]]), light);
    fill(b, rect(9, 7, 21, 7), gold);
    dot(b, [[3, 6], [26, 4], [4, 14], [25, 15], [7, 2], [23, 10]], [255, 248, 200]);
    face(b, skin, null, [250, 252, 255], { white: [200, 230, 255] });
    return b;
  },
  vampire() {
    const b = new P.Buf(S, S), skin = R(300, 0.08, 0.6, 0.93), hair = R(250, 0.18, 0.05, 0.22), velvet = R(352, 0.55, 0.13, 0.42), shirt = R(40, 0.1, 0.7, 0.95);
    fill(b, poly([[4, 26], [5, 12], [10, 18], [10, 26]]), velvet, 0.1); fill(b, poly([[26, 26], [25, 12], [20, 18], [20, 26]]), velvet);
    fill(b, and(ell(15, 32, 13, 10), (x, y) => y >= 21), velvet);
    fill(b, poly([[13, 21], [17, 21], [15, 26]]), shirt);
    fill(b, rect(12, 18, 17, 22), skin, -0.2);
    fill(b, ell(15, 12.5, 5.6, 7.3), skin);
    fill(b, and(ell(15, 10, 6.6, 6), (x, y) => y < 8 || (y < 10 && x < 11) || (y < 10 && x > 19)), hair);
    face(b, skin, hair[0], [230, 40, 56], { white: [250, 220, 220] });
    dot(b, [[14, 19], [16, 19]], [250, 250, 250]);
    return b;
  },
  lycan() {
    const b = new P.Buf(S, S), fur = R(220, 0.1, 0.3, 0.8), dark = R(220, 0.12, 0.12, 0.4);
    for (let y = 16; y < S; y++) for (let x = 0; x < S; x++) {
      const nx = (x + 0.5 - 15) / 13.5, ny = (y + 0.5 - 31) / 12 + (P.noise(x * 0.7, y * 0.7, 5) - 0.5) * 0.35;
      if (nx * nx + ny * ny <= 1) b.pset(x, y, fur[P.band(0.55 - nx * 0.3 - (y - 16) / 30, 4, x, y, 0.3)]);
    }
    fill(b, poly([[8, 9], [9, 1], [13, 7]]), fur); fill(b, poly([[22, 9], [21, 1], [17, 7]]), fur, -0.1);
    dot(b, [[9, 4], [10, 5], [21, 4], [20, 5]], dark[0]);
    fill(b, ell(15, 12, 6.8, 6.6), fur);
    fill(b, ell(15, 17.2, 4, 3.4), fur, 0.1);
    dot(b, [[14, 15], [15, 15], [16, 15]], [26, 20, 30]);
    dot(b, [[11, 11], [12, 12], [19, 11], [18, 12]], [255, 180, 40]);
    dot(b, [[12, 19], [13, 20], [15, 20], [17, 20], [18, 19]], [240, 236, 222]);
    dot(b, [[14, 20], [16, 20]], dark[0]);
    return b;
  },
});

module.exports = { PORTRAITS, NEW };

if (require.main === module) {
  const names = Object.keys(PORTRAITS);
  const out = names.map((n) => ({ n, buf: P.outline(PORTRAITS[n](), OUTLINE) }));
  // Framed 1x and 2x, as the app would show them, on its two panel backgrounds.
  const framed = (bg) => {
    const b = new P.Buf(names.length * 72 + 4, 112); // all 15, approved ones first
    b.rect(0, 0, b.w, b.h, bg);
    out.forEach(({ buf }, i) => {
      const x = i * 72 + 4, tile = [bg[0] * 0.88, bg[1] * 0.88, bg[2] * 0.88];
      b.rect(x, 4, x + 36, 40, tile);
      b.sprite(buf, x + 2, 6);
      b.rect(x, 44, x + 68, 108, tile);
      b.sprite(buf.scaled(2), x + 2, 44);
    });
    return b;
  };
  const zoomed = P.sheet(out.map(({ n, buf }) => ({ buf, label: NEW.includes(n) ? `new ${n}` : n, scale: 8 })), { cols: 8 });
  const inApp = P.sheet([
    { buf: framed([22, 26, 36]), label: "1x and 2x on night panel", scale: 2 },
    { buf: framed([238, 228, 204]), label: "1x and 2x on day panel", scale: 2 },
  ], { cols: 2 });
  P.save(P.sheet([zoomed, inApp], { cols: 1, scale: 1 }), path.join(__dirname, "portraits.png"));
  for (const { n, buf } of out) {
    const cc = P.colorCount(buf);
    console.log(n.padEnd(11), "colours", String(cc.length).padStart(2), "top share", (cc[0].share * 100).toFixed(0) + "%", "edge", JSON.stringify(Object.fromEntries(Object.entries(P.edgeCheck(buf)).map(([k, v]) => [k, v.length]))));
  }
  if (!process.argv.includes("--emit")) { console.log("preview only - run with --emit to write web/public/assets/portraits"); return; }
  // The web app's copies: one 32x32 PNG per race, shown with image-rendering: pixelated.
  const dir = path.join(__dirname, "../web/public/assets/portraits");
  require("fs").mkdirSync(dir, { recursive: true });
  for (const { n, buf } of out) P.save(buf, path.join(dir, `${n}.png`));
  console.log("emitted", out.length, "portraits");
}
