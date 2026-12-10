// Terrain look preview. Run: node art-preview/terrain.js [path/to/*_web.json]  -> art-preview/terrain.png
// Paints the basemap the way web/src/map/basemap.ts will: pixel-cut biome borders, flat colour bands with dither
// only at band edges, stepped sea depth, sand rim and foam on the coast, pixel stamps for trees and relief.
"use strict";
const path = require("path");
const fs = require("fs");
const P = require(path.join(process.env.USERPROFILE || "", ".claude/skills/codixel/core/pixel.js"));

// ---- Same noise as web/src/map/geometry.ts ---------------------------------------------------------
function hash2(x, y, seed = 0) {
  let h = Math.imul(x | 0, 374761393) ^ Math.imul(y | 0, 668265263) ^ Math.imul(seed | 0, 2246822519);
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}
function valueNoise(x, y, freq, seed) {
  const fx = x * freq, fy = y * freq, ix = Math.floor(fx), iy = Math.floor(fy), tx = fx - ix, ty = fy - iy;
  const u = tx * tx * (3 - 2 * tx), v = ty * ty * (3 - 2 * ty);
  const a = hash2(ix, iy, seed), b = hash2(ix + 1, iy, seed), c = hash2(ix, iy + 1, seed), d = hash2(ix + 1, iy + 1, seed);
  return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v;
}
const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map((v) => (v + 0.5) / 16);
const bt = (x, y) => BAYER[((y & 3) << 2) | (x & 3)];
/** 0..1 -> one of n flat bands; only a strip `w` (fraction of a band) around each band edge is dithered. */
function band(v, n, x, y, w = 0.35) {
  const s = Math.max(0, Math.min(0.99999, v)) * n;
  const k = Math.floor(s), f = s - k;
  if (k > 0 && f < w / 2 && bt(x, y) < 0.5 - f / w) return k - 1;
  if (k < n - 1 && f > 1 - w / 2 && bt(x, y) < 0.5 - (1 - f) / w) return k + 1;
  return k;
}

// ---- Palettes: every ramp runs dark -> light, darks lean cool and lights lean warm ------------------
const THEMES = {
  light: {
    water: [[104, 206, 212], [74, 184, 204], [50, 140, 186], [34, 96, 154]], // shallow -> deep
    foam: [236, 248, 240], sand: [[214, 184, 122], [238, 214, 152]], river: [64, 160, 196], corridor: [150, 52, 38],
    biome: {
      ".": [[64, 124, 80], [92, 156, 80], [120, 184, 86], [160, 204, 98]],
      F: [[30, 82, 66], [46, 108, 66], [64, 134, 68], [94, 158, 74]],
      V: [[58, 40, 54], [82, 58, 60], [104, 76, 70], [136, 102, 82]],
      T: [[150, 170, 202], [192, 208, 228], [226, 236, 244], [246, 249, 248]],
      C: [[150, 160, 96], [182, 188, 110], [212, 206, 132], [234, 222, 156]],
      U: [[64, 54, 98], [88, 74, 122], [112, 96, 142], [140, 124, 164]],
      X: [[70, 36, 92], [104, 54, 124], [136, 74, 150], [170, 104, 172]],
    },
    stamp: {
      d: [28, 72, 58], g: [50, 122, 66], l: [104, 174, 80], m: [36, 96, 62], t: [104, 70, 50],
      q: [62, 58, 80], R: [118, 112, 126], r: [170, 162, 156], S: [196, 208, 228], s: [248, 249, 244],
      V: [58, 44, 58], v: [94, 74, 76], f: [255, 140, 40], y: [255, 232, 120], F: [196, 58, 40],
    },
  },
  dark: {
    water: [[34, 112, 136], [26, 96, 126], [18, 62, 96], [12, 34, 62]],
    foam: [150, 196, 204], sand: [[98, 90, 76], [128, 116, 92]], river: [30, 104, 132], corridor: [214, 92, 64],
    biome: {
      ".": [[24, 56, 52], [36, 78, 56], [46, 98, 58], [66, 120, 64]],
      F: [[12, 38, 42], [20, 54, 46], [28, 72, 48], [42, 92, 54]],
      V: [[42, 22, 36], [64, 34, 40], [88, 44, 42], [116, 62, 48]],
      T: [[56, 72, 104], [76, 98, 128], [96, 122, 146], [126, 150, 170]],
      C: [[52, 70, 56], [70, 90, 64], [90, 108, 74], [110, 124, 84]],
      U: [[30, 26, 44], [42, 36, 54], [56, 48, 70], [72, 62, 88]],
      X: [[40, 22, 52], [56, 30, 70], [72, 40, 88], [96, 58, 108]],
    },
    stamp: {
      d: [8, 30, 34], g: [22, 62, 48], l: [52, 104, 64], m: [14, 46, 42], t: [62, 44, 40],
      q: [18, 18, 32], R: [62, 64, 86], r: [104, 108, 126], S: [118, 138, 170], s: [182, 198, 216],
      V: [34, 24, 38], v: [64, 44, 52], f: [255, 122, 40], y: [255, 216, 112], F: [172, 48, 36],
    },
  },
};

// ---- Terrain stamps (char grids; L / D lighten / darken the ground under them) -----------------------
const G = (w, h) => Array.from({ length: h }, () => Array(w).fill("."));
const set = (g, x, y, c) => y >= 0 && y < g.length && x >= 0 && x < g[0].length && (g[y][x] = c);
function outline(g, ch, skip = "t") {
  const o = g.map((r) => r.slice());
  for (let y = 0; y < g.length; y++) for (let x = 0; x < g[0].length; x++) {
    if (g[y][x] !== ".") continue;
    const hit = [[1, 0], [-1, 0], [0, 1], [0, -1]].some(([dx, dy]) => { const v = g[y + dy]?.[x + dx]; return v && v !== "." && v !== ch && !skip.includes(v); });
    if (hit) o[y][x] = ch;
  }
  return o.map((r) => r.join(""));
}
function pine(hw, trunk) {
  const W = Math.max(...hw) * 2 + 3, cx = (W - 1) / 2, g = G(W, hw.length + trunk + 2);
  hw.forEach((w, i) => { const y = i + 1, tierEnd = i === hw.length - 1 || hw[i + 1] < w; for (let x = cx - w; x <= cx + w; x++) set(g, x, y, tierEnd && x > cx - w ? "g" : x <= cx ? "l" : "g"); });
  for (let k = 0; k < trunk; k++) set(g, cx, hw.length + 1 + k, "t");
  return outline(g, "d");
}
function oak() {
  const g = G(9, 9);
  for (let y = 1; y <= 5; y++) for (let x = 1; x <= 7; x++) {
    const dx = x - 4, dy = (y - 3) * 1.25;
    if (dx * dx + dy * dy > 9.5) continue;
    set(g, x, y, dx + dy < -1.2 ? "l" : dy > 1.2 || dx > 1.6 ? "m" : "g");
  }
  set(g, 4, 6, "t"); set(g, 4, 7, "t");
  return outline(g, "d");
}
function mountain(h, snow, slope = 1) {
  const W = Math.ceil(h * slope) * 2 + 3, cx = (W - 1) / 2, g = G(W, h + 2);
  for (let i = 0; i < h; i++) {
    const hw = i * slope;
    for (let x = Math.round(cx - hw); x <= Math.round(cx + hw); x++) {
      const lit = x - cx < (i - h * 0.35) * 0.35; // ridge leans right as it descends
      set(g, x, i + 1, i < snow ? (lit ? "s" : "S") : lit ? "r" : "R");
    }
  }
  return outline(g, "q");
}
function volcano() {
  const h = 7, g = G(15, h + 2), cx = 7;
  for (let i = 0; i < h; i++) {
    const hw = 1.5 + i * 0.85;
    for (let x = Math.round(cx - hw); x <= Math.round(cx + hw); x++) set(g, x, i + 1, x - cx < (i - 2) * 0.3 ? "v" : "V");
  }
  set(g, 6, 1, "y"); set(g, 7, 1, "f"); set(g, 8, 1, "f");
  for (const [x, y, c] of [[6, 2, "f"], [5, 3, "F"], [5, 4, "f"], [4, 5, "F"], [8, 2, "F"]]) set(g, x, y, c);
  return outline(g, "q");
}
const STAMPS = {
  pineA: pine([0, 1, 2, 1, 2, 3], 1),
  pineB: pine([0, 1, 1, 2], 1),
  oak: oak(),
  mountainA: mountain(8, 3, 0.95),
  mountainB: mountain(6, 2, 1.05),
  volcano: volcano(),
  hill: ["..LLL..", ".LLLLD.", "LLLDDDD"],
};

// ---- Painter -------------------------------------------------------------------------------------
function paintTerrain(grid, theme, seed) {
  const T = THEMES[theme];
  const PAD = 6, W = grid.width, H = grid.height, GW = W + PAD * 2, GH = H + PAD * 2;
  const ppt = Math.max(8, Math.min(12, Math.floor(2520 / Math.max(GW, GH))));
  const CW = GW * ppt, CH = GH * ppt, N = GW * GH;
  const land = new Float32Array(N), elev = new Float32Array(N), code = new Array(N).fill(null);
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    const c = grid.rows[y][x], i = (y + PAD) * GW + x + PAD;
    if (c === "~") continue;
    land[i] = 1; code[i] = T.biome[c] ? c : ".";
    elev[i] = grid.elevationRows ? (parseInt(grid.elevationRows[y][x], 36) || 0) / 35 : 0.4;
  }
  const mask = new Float32Array(N);
  for (let y = 1; y < GH - 1; y++) for (let x = 1; x < GW - 1; x++) {
    let s = 0;
    for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) s += land[(y + dy) * GW + x + dx] * (dx ? 1 : 2) * (dy ? 1 : 2);
    mask[y * GW + x] = s / 16;
  }
  const dist = new Float32Array(N);
  for (let i = 0; i < N; i++) dist[i] = land[i] ? 0 : 1e9;
  const relax = (i, j, w) => { if (dist[j] + w < dist[i]) dist[i] = dist[j] + w; };
  for (let y = 0; y < GH; y++) for (let x = 0; x < GW; x++) { const i = y * GW + x; if (x > 0) relax(i, i - 1, 1); if (y > 0) { relax(i, i - GW, 1); if (x > 0) relax(i, i - GW - 1, 1.414); if (x < GW - 1) relax(i, i - GW + 1, 1.414); } }
  for (let y = GH - 1; y >= 0; y--) for (let x = GW - 1; x >= 0; x--) { const i = y * GW + x; if (x < GW - 1) relax(i, i + 1, 1); if (y < GH - 1) { relax(i, i + GW, 1); if (x < GW - 1) relax(i, i + GW + 1, 1.414); if (x > 0) relax(i, i + GW - 1, 1.414); } }
  const shade = new Float32Array(N);
  for (let y = 1; y < GH - 1; y++) for (let x = 1; x < GW - 1; x++) {
    const i = y * GW + x;
    if (!land[i]) continue;
    const e = (j) => (land[j] ? elev[j] : elev[i]);
    shade[i] = Math.max(-0.28, Math.min(0.22, (e(i - GW - 1) + e(i - GW) + e(i - 1) - e(i + GW + 1) - e(i + GW) - e(i + 1)) * 0.9));
  }

  // Pass 1: land / sea per pixel (noisy 0.5 contour of the blurred land field, as today).
  const isLand = new Uint8Array(CW * CH);
  const at = (px, py) => {
    const f = (p, n) => Math.max(0, Math.min(n - 1.0001, (p + 0.5) / ppt - 0.5));
    const fx = f(px, GW), fy = f(py, GH), x0 = Math.min(GW - 2, Math.floor(fx)), y0 = Math.min(GH - 2, Math.floor(fy));
    const tx = fx - x0, ty = fy - y0, a = y0 * GW + x0;
    return { a, b: a + 1, c: a + GW, d: a + GW + 1, wa: (1 - tx) * (1 - ty), wb: tx * (1 - ty), wc: (1 - tx) * ty, wd: tx * ty };
  };
  const lerp4 = (arr, s) => arr[s.a] * s.wa + arr[s.b] * s.wb + arr[s.c] * s.wc + arr[s.d] * s.wd;
  for (let py = 0; py < CH; py++) for (let px = 0; px < CW; px++) {
    const s = at(px, py), u = (px + 0.5) / ppt, v = (py + 0.5) / ppt;
    let m = lerp4(mask, s);
    if (m > 0.15 && m < 0.85) m += (valueNoise(u, v, 1.7, seed) - 0.5) * 0.22 + (valueNoise(u, v, 4.1, seed + 1) - 0.5) * 0.08;
    isLand[py * CW + px] = m >= 0.5 ? 1 : 0;
  }
  // Pixel distance to the other side of the coast (0 = not within 3 px), for the sand rim and the foam.
  const coastD = new Uint8Array(CW * CH);
  for (let py = 0; py < CH; py++) for (let px = 0; px < CW; px++) {
    const me = isLand[py * CW + px];
    for (let k = 1; k <= 3 && !coastD[py * CW + px]; k++) {
      for (const [dx, dy] of [[k, 0], [-k, 0], [0, k], [0, -k]]) {
        const x = px + dx, y = py + dy;
        if (x >= 0 && y >= 0 && x < CW && y < CH && isLand[y * CW + x] !== me) { coastD[py * CW + px] = k; break; }
      }
    }
  }

  // Pass 2: colour.
  const rgba = new Uint8ClampedArray(CW * CH * 4);
  const corridorU = grid.dangerCorridorX + PAD;
  const sandW = ppt >= 10 ? 2 : 1;
  for (let py = 0; py < CH; py++) for (let px = 0; px < CW; px++) {
    const s = at(px, py), u = (px + 0.5) / ppt, v = (py + 0.5) / ppt, i = py * CW + px, cd = coastD[i];
    let col;
    if (isLand[i]) {
      // Biome: the tile under a noise-warped sample point, so borders are organic instead of tile squares.
      const wu = u + (valueNoise(u, v, 0.9, seed + 31) - 0.5) * 1.2 + (valueNoise(u, v, 2.7, seed + 32) - 0.5) * 0.35;
      const wv = v + (valueNoise(u, v, 0.9, seed + 33) - 0.5) * 1.2 + (valueNoise(u, v, 2.7, seed + 34) - 0.5) * 0.35;
      const tx = Math.floor(wu), ty = Math.floor(wv), tj = ty * GW + tx;
      let best = tx >= 0 && ty >= 0 && tx < GW && ty < GH && land[tj] ? code[tj] : null;
      if (!best) {
        let bw = -1;
        for (const [k, wk] of [["a", "wa"], ["b", "wb"], ["c", "wc"], ["d", "wd"]]) if (land[s[k]] && s[wk] > bw) { bw = s[wk]; best = code[s[k]]; }
      }
      const ramp = T.biome[best ?? "."];
      const val = 0.55 + lerp4(shade, s) * 1.7 + (valueNoise(u, v, 0.45, seed + 21) - 0.5) * 0.3 + (valueNoise(u, v, 1.6, seed + 22) - 0.5) * 0.1;
      col = ramp[band(val, 4, px, py)];
      if (cd && cd <= sandW && best !== "T") col = T.sand[cd === 1 ? 0 : 1];
      if (u >= corridorU && (((px - py) % 12) + 12) % 12 === 0) col = P.mix(col, T.corridor, 0.26);
    } else {
      const dd = lerp4(dist, s), edge = Math.min(u, GW - u, v, GH - v);
      // Depth from coast distance, wobbled by noise so the bands read as seabed, not even rings.
      let t = Math.min(1, Math.max(0, (dd + (valueNoise(u, v, 0.55, seed + 41) - 0.5) * 1.6 - 0.3) / 4.5));
      t = Math.max(t, 1 - Math.min(1, edge / 3));
      col = T.water[band(t, 4, px, py)];
      if (cd === 1) col = P.mix(col, T.foam, 0.8);
      else if (cd === 2 && (px + py) % 2 === 0) col = P.mix(col, T.foam, 0.35);
    }
    rgba.set([col[0], col[1], col[2], 255], i * 4);
  }

  // Lakes and rivers (the app keeps its vector pass; the preview draws simple pixel versions).
  const plot = (x, y, col) => { x = Math.round(x); y = Math.round(y); if (x >= 0 && y >= 0 && x < CW && y < CH) rgba.set([col[0], col[1], col[2], 255], (y * CW + x) * 4); };
  const toPx = (t) => (t + PAD + 0.5) * ppt;
  for (const lake of grid.lakes ?? []) {
    const r = Math.max(0.55, Math.sqrt(lake.tileCount / Math.PI) * 0.85) * ppt;
    const cx = toPx(lake.center[0]), cy = toPx(lake.center[1]);
    for (let y = -r; y <= r; y++) for (let x = -r; x <= r; x++) { const q = (x * x) / (r * r) + (y * y) / (r * r * 0.64); if (q <= 1) plot(cx + x, cy + y, q > 0.75 ? T.water[0] : T.water[1]); }
  }
  for (const rv of grid.rivers ?? []) {
    const pts = rv.points.map(([x, y]) => [toPx(x), toPx(y)]);
    for (let k = 1; k < pts.length; k++) {
      const [x0, y0] = pts[k - 1], [x1, y1] = pts[k], n = Math.ceil(Math.hypot(x1 - x0, y1 - y0));
      const wide = rv.discharge > 8 && k > pts.length * 0.4;
      for (let j = 0; j <= n; j++) { const x = x0 + ((x1 - x0) * j) / n, y = y0 + ((y1 - y0) * j) / n; plot(x, y, T.river); if (wide) plot(x + 1, y, T.river); }
    }
  }

  // Stamps: same placement and thinning rules as the current glyph pass, drawn back to front.
  const glyphs = [], buckets = new Map();
  const fits = (x, y, minD) => { for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) for (const [qx, qy] of buckets.get((Math.floor(y) + dy) * 10007 + Math.floor(x) + dx) ?? []) if (Math.hypot(qx - x, qy - y) < minD) return false; return true; };
  const place = (g) => { glyphs.push(g); const k = Math.floor(g.y) * 10007 + Math.floor(g.x); (buckets.get(k) ?? buckets.set(k, []).get(k)).push([g.x, g.y]); };
  const lf = grid.landformRows;
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    if (lf?.[y]?.[x] !== "M") continue;
    const gx = x + 0.5 + (hash2(x, y, seed + 3) - 0.5) * 0.4, gy = y + 0.5 + (hash2(x, y, seed + 4) - 0.5) * 0.3;
    const id = grid.rows[y][x] === "V" ? "volcano" : hash2(x, y, seed + 5) < 0.6 ? "mountainA" : "mountainB";
    if (fits(gx, gy, 1.15)) place({ id, x: gx, y: gy });
  }
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    if (lf?.[y]?.[x] !== "H") continue;
    const gx = x + 0.5 + (hash2(x, y, seed + 6) - 0.5) * 0.5, gy = y + 0.5;
    if (fits(gx, gy, 1.6)) place({ id: "hill", x: gx, y: gy });
  }
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    if (grid.rows[y][x] !== "F") continue;
    for (let k = 0; k < 2; k++) {
      const gx = x + 0.2 + hash2(x * 3 + k, y, seed + 8) * 0.6, gy = y + 0.25 + hash2(x, y * 3 + k, seed + 9) * 0.6;
      const r = hash2(x + k, y, seed);
      if (fits(gx, gy, 0.85)) place({ id: r < 0.45 ? "pineA" : r < 0.75 ? "pineB" : "oak", x: gx, y: gy });
    }
  }
  glyphs.sort((a, b) => a.y - b.y);
  for (const g of glyphs) {
    const rows = STAMPS[g.id], h = rows.length, w = rows[0].length;
    const ox = Math.round((g.x + PAD) * ppt - w / 2), oy = Math.round((g.y + PAD) * ppt - h * 0.75);
    rows.forEach((row, y) => [...row].forEach((ch, x) => {
      if (ch === ".") return;
      const X = ox + x, Y = oy + y;
      if (X < 0 || Y < 0 || X >= CW || Y >= CH) return;
      const o = (Y * CW + X) * 4;
      const col = ch === "L" || ch === "D" ? [rgba[o], rgba[o + 1], rgba[o + 2]].map((c) => c * (ch === "L" ? 1.14 : 0.8)) : T.stamp[ch];
      rgba.set([col[0], col[1], col[2], 255], o);
    }));
  }
  return { w: CW, h: CH, rgba, ppt, PAD, glyphs };
}

module.exports = { THEMES, STAMPS, paintTerrain, band };

if (require.main === module) {
  const file = process.argv[2] || path.join(__dirname, "../output/sim_seed42_700y_web.json");
  const data = JSON.parse(fs.readFileSync(file, "utf8"));
  const meta = data.metadata ?? data;
  const grid = meta.biomeGrid, seed = meta.seed ?? 42;
  const toBuf = (r) => { const b = new P.Buf(r.w, r.h); for (let i = 0; i < r.w * r.h; i++) b.px[i] = P.rgb(r.rgba[i * 4], r.rgba[i * 4 + 1], r.rgba[i * 4 + 2]); return b; };
  const day = paintTerrain(grid, "light", seed), night = paintTerrain(grid, "dark", seed);
  // Crop on the densest mountain cluster that touches the coast.
  let best = [0, 0], bs = -1;
  for (let y = 0; y < grid.height - 12; y += 2) for (let x = 0; x < grid.width - 16; x += 2) {
    let s = 0, sea = 0;
    for (let j = 0; j < 12; j++) for (let i = 0; i < 16; i++) { if (grid.landformRows?.[y + j]?.[x + i] === "M") s += 2; if (grid.rows[y + j][x + i] === "F") s += 0.3; if (grid.rows[y + j][x + i] === "~") sea++; }
    if (sea > 20 && sea < 110 && s > bs) { bs = s; best = [x, y]; }
  }
  const crop = (r) => P.crop(toBuf(r), (best[0] + r.PAD) * r.ppt, (best[1] + r.PAD) * r.ppt, 16 * r.ppt, 12 * r.ppt);
  const stampSheet = (theme) => {
    const items = Object.entries(STAMPS).map(([id, rows]) => {
      const b = new P.Buf(rows[0].length + 4, rows.length + 4);
      b.rect(0, 0, b.w, b.h, THEMES[theme].biome[id.startsWith("m") || id === "volcano" ? "V" : "."][2]);
      rows.forEach((row, y) => [...row].forEach((ch, x) => { if (ch === ".") return; const base = THEMES[theme].biome["."][2]; b.pset(x + 2, y + 2, ch === "L" ? base.map((c) => c * 1.14) : ch === "D" ? base.map((c) => c * 0.8) : THEMES[theme].stamp[ch]); }));
      return { buf: b, label: id, scale: 8 };
    });
    return P.sheet(items, { cols: 7 });
  };
  const sheet = P.sheet([
    { buf: toBuf(day), label: "day 1x", scale: 1 },
    { buf: toBuf(night), label: "night 1x", scale: 1 },
    { buf: crop(day), label: "day zoom 4x", scale: 4 },
    { buf: crop(night), label: "night zoom 4x", scale: 4 },
    { buf: stampSheet("light"), label: "stamps day", scale: 1 },
    { buf: stampSheet("dark"), label: "stamps night", scale: 1 },
  ], { cols: 2 });
  P.save(sheet, path.join(__dirname, "terrain.png"));
  // The web app's copy of the palettes and stamps.
  const j = (v) => JSON.stringify(v);
  const themeTs = (t) => `{\n    water: ${j(t.water)},\n    foam: ${j(t.foam)},\n    sand: ${j(t.sand)},\n    biome: {\n${Object.entries(t.biome).map(([k, v]) => `      ${j(k)}: ${j(v)},`).join("\n")}\n    },\n    stamp: ${j(t.stamp)},\n  }`;
  fs.writeFileSync(path.join(__dirname, "../web/src/map/terrainData.ts"),
    `// GENERATED by art-preview/terrain.js (node art-preview/terrain.js). Edit the terrain there, not here.\n\n` +
    `type RGB = [number, number, number];\n\n` +
    `export interface TerrainPalette {\n  /** Sea depth bands, shallow -> deep. */\n  water: RGB[];\n  foam: RGB;\n  /** Wet then dry sand. */\n  sand: RGB[];\n  /** Four shades per biome code, dark -> light. */\n  biome: Record<string, RGB[]>;\n  stamp: Record<string, RGB>;\n}\n\n` +
    `export const TERRAIN: Record<'light' | 'dark', TerrainPalette> = {\n  light: ${themeTs(THEMES.light)},\n  dark: ${themeTs(THEMES.dark)},\n};\n\n` +
    `/** Terrain stamps: one char per pixel; "L"/"D" lighten/darken the ground, other chars come from stamp colours. */\n` +
    `export const STAMPS = {\n${Object.entries(STAMPS).map(([k, rows]) => `  ${k}: ${j(rows)},`).join("\n")}\n} satisfies Record<string, string[]>;\n`);
  const dayBuf = toBuf(day);
  const counts = P.colorCount(dayBuf).slice(0, 6).map((c) => (c.share * 100).toFixed(1) + "%").join(" ");
  console.log(`map ${day.w}x${day.h} ppt ${day.ppt}, stamps ${day.glyphs.length}, crop at tile ${best}, top colour shares: ${counts}`);
}
