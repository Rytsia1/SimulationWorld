// Biome header banners, 120x40 scenes drawn in code. Run: node art-preview/banners.js -> art-preview/banners.png
"use strict";
const path = require("path");
const P = require(path.join(process.env.USERPROFILE || "", ".claude/skills/codixel/core/pixel.js"));

const W = 120, H = 40;
// Ramps dark -> light; small hue shift so skies stay blue instead of drifting purple/olive.
const R = (hue, sat, l0, l1, n = 4, shift = 24) => P.hueRamp(n, { hue, sat, light: [l0, l1], shift }).map(P.unpack);
const haze = (cols, to, k) => cols.map((c) => P.mix(c, to, k));

/** Sky in flat bands: `cols` dark -> light, darkest at the top. */
const sky = (b, cols, y1) => {
  P.sky(b, { cols: cols.slice().reverse(), y0: 0, y1 });
  b.rect(0, y1, W, H, cols[cols.length - 1]); // horizon colour below, so no gap is ever left transparent
};

/** Cumulus: a few puffs with a flat base; lit on top, one step darker underneath. */
function cloud(b, cx, cy, w, cols) {
  const puffs = [[-0.32, 0, 0.26], [0, -0.18, 0.34], [0.3, 0.02, 0.24], [0.12, -0.05, 0.28]];
  for (let y = Math.floor(cy - w * 0.6); y <= cy + 1; y++) for (let x = Math.floor(cx - w * 0.7); x <= cx + w * 0.7; x++) {
    let inside = false, top = 1e9;
    for (const [ox, oy, r] of puffs) { const dx = x - (cx + ox * w), dy = y - (cy + oy * w); if (dx * dx + dy * dy <= (r * w) ** 2) { inside = true; top = Math.min(top, cy + oy * w - r * w); } }
    if (!inside) continue;
    b.pset(x, y, y >= cy - 1 ? cols[0] : y - top < 2 ? cols[2] : cols[1]);
  }
}

/** Ridge line filled downward; faces turned toward the light (top left) are lit, the rest shaded, snow above snowLine. */
function ridge(b, o) {
  const top = (x) => o.base - o.amp * P.fbm(x * o.freq, 0.5, 3, o.seed) ** (o.peak ?? 1);
  for (let x = 0; x < W; x++) {
    const t = top(x), slope = top(x + 2) - top(x - 2);
    for (let y = Math.ceil(t); y < (o.bottom ?? H); y++) {
      const lit = slope < 0.15;
      const snowy = o.snowLine !== undefined && y < o.snowLine + (P.noise(x * 0.3, 0, 8) - 0.5) * 3;
      const cols = snowy ? o.snowCols : o.cols;
      const k = (lit ? 2 : 1) - (y - t > (o.fade ?? 99) ? 1 : 0);
      b.pset(x, y, cols[Math.max(0, k)]);
    }
  }
}

/** Ground band from y0 down, lit at its top edge. */
const ground = (b, y0, cols, wobble = 1, seed = 5) => {
  for (let x = 0; x < W; x++) {
    const t = y0 + Math.round((P.fbm(x * 0.05, 3.3, 2, seed) - 0.5) * wobble * 2);
    for (let y = t; y < H; y++) b.pset(x, y, cols[P.band(0.85 - ((y - t) / Math.max(1, H - t)) * 0.7, cols.length, x, y, 0.3)]);
  }
};

/** Tiered pine: left half lit, right half shaded, darkest row under each tier; optional snow on the tiers. */
function pine(b, x, base, h, cols, bark, snow) {
  const tiers = h >= 12 ? 3 : 2, th = (h - 2) / tiers;
  for (let i = 0; i < tiers; i++) {
    const y0 = base - h + i * th * 0.85, y1 = y0 + th + 1, wmax = 1.5 + (i + 1) * (h / 9);
    for (let y = Math.floor(y0); y <= y1; y++) {
      const hw = Math.round(((y - y0) / (y1 - y0)) * wmax);
      for (let dx = -hw; dx <= hw; dx++) {
        const c = y >= Math.floor(y1) ? (dx < 0 ? cols[1] : cols[0]) : dx <= 0 ? cols[2] : cols[1];
        b.pset(x + dx, y, snow && y === Math.floor(y0) + 1 && dx <= 0 ? snow : c);
      }
    }
  }
  b.pset(x, base - h, cols[3]);
  b.pset(x, base, bark); b.pset(x, base - 1, bark);
}

/** Small broadleaf tree: lit top-left disc on a short trunk. */
function roundTree(b, x, base, r, cols, bark) {
  const cy = base - r - 2;
  for (let y = Math.floor(cy - r); y <= cy + r; y++) for (let dx = -Math.ceil(r); dx <= r; dx++) {
    const dy = y - cy;
    if (dx * dx + dy * dy > r * r + 0.6) continue;
    b.pset(x + dx, y, dx + dy < -r * 0.5 ? cols[3] : dx + dy > r * 0.5 || dy > r * 0.55 ? cols[0] : dx + dy < 0 ? cols[2] : cols[1]);
  }
  b.pset(x, base, bark); b.pset(x, base - 1, bark);
}

const BANNERS = {
  coastal() {
    const b = new P.Buf(W, H);
    sky(b, R(205, 0.55, 0.56, 0.86), 20);
    const cl = R(212, 0.2, 0.74, 0.97, 3);
    cloud(b, 30, 10, 14, cl); cloud(b, 88, 7, 10, cl);
    const sea = R(198, 0.5, 0.3, 0.62);
    for (let y = 20; y < H; y++) for (let x = 0; x < W; x++) {
      const v = 0.92 - ((y - 20) / 20) * 0.6 + (P.noise(x * 0.12, y * 0.9, 7) - 0.5) * 0.18;
      b.pset(x, y, sea[P.band(v, 4, x, y, 0.3)]);
    }
    // Glints on the water: short horizontal dashes, sparse.
    for (let i = 0; i < 14; i++) { const x = (i * 37) % 112 + 4, y = 22 + (i * 11) % 15; b.pset(x, y, sea[3]); b.pset(x + 1, y, sea[3]); }
    const sand = R(42, 0.45, 0.62, 0.86, 3), grass = R(95, 0.45, 0.3, 0.56, 3), foam = [236, 246, 240];
    for (let x = 0; x < 80; x++) {
      const shore = Math.round(25 + (x / 80) * 13 + Math.sin(x * 0.13) * 1.2);
      const dune = shore + 4 - Math.round(P.fbm(x * 0.06, 1, 2, 9) * 3);
      b.pset(x, shore, foam);
      for (let y = shore + 1; y < H; y++) b.pset(x, y, y >= dune ? grass[P.band(0.85 - (y - dune) * 0.08, 3, x, y)] : sand[P.band(0.95 - (y - shore) * 0.09, 3, x, y)]);
    }
    const rock = R(220, 0.12, 0.3, 0.6, 3);
    for (const [x, y] of [[62, 34], [64, 35]]) { b.pset(x, y, rock[2]); b.pset(x + 1, y, rock[1]); b.pset(x, y + 1, rock[1]); b.pset(x + 1, y + 1, rock[0]); }
    return b;
  },
  plains() {
    const b = new P.Buf(W, H), air = [196, 218, 232];
    sky(b, R(208, 0.5, 0.58, 0.88), 24);
    const cl = R(212, 0.18, 0.76, 0.97, 3);
    cloud(b, 24, 9, 12, cl); cloud(b, 74, 12, 16, cl); cloud(b, 108, 7, 8, cl);
    ridge(b, { base: 25, amp: 9, freq: 0.025, seed: 4, cols: haze(R(115, 0.32, 0.36, 0.58), air, 0.45) });
    ridge(b, { base: 30, amp: 7, freq: 0.04, seed: 7, cols: haze(R(100, 0.45, 0.34, 0.62), air, 0.15), fade: 4 });
    const leaf = R(115, 0.5, 0.2, 0.52), bark = [92, 62, 44];
    for (const [x, base, r] of [[14, 29, 2.4], [20, 30, 1.8], [70, 27, 2.6], [101, 29, 2.2]]) roundTree(b, x, base, r, haze(leaf, air, 0.1), bark);
    ground(b, 33, R(75, 0.52, 0.38, 0.68), 0.8, 3);
    P.grass(b, { x0: 0, x1: W, count: 160, ground: () => H, hmin: 2, hmax: 5, cols: R(70, 0.55, 0.42, 0.72, 3), seed: 4 });
    return b;
  },
  forest() {
    const b = new P.Buf(W, H), air = [182, 212, 214];
    sky(b, R(198, 0.42, 0.6, 0.88), 28);
    const leaf = R(150, 0.42, 0.14, 0.46), bark = [70, 50, 40];
    for (let i = 0; i < 17; i++) pine(b, i * 7 + 2 + ((i * 3) % 3), 26, 11 + ((i * 7) % 5), haze(leaf, air, 0.5), haze([bark], air, 0.5)[0]);
    ground(b, 27, haze(R(140, 0.4, 0.2, 0.42), air, 0.5), 0.6, 9);
    for (let i = 0; i < 9; i++) pine(b, i * 13 + 7 + ((i * 5) % 5), 37, 19 + ((i * 3) % 6), leaf, bark);
    ground(b, 37, R(115, 0.42, 0.14, 0.32), 0.5, 2);
    return b;
  },
  volcanic() {
    const b = new P.Buf(W, H);
    sky(b, R(12, 0.5, 0.14, 0.46, 4, 8), 30);
    const cone = (x) => 30 - Math.max(0, 21 - Math.abs(x - 62) * 0.6) + (P.fbm(x * 0.15, 2, 2, 5) - 0.5) * 1.6;
    const rock = R(345, 0.16, 0.1, 0.34);
    for (let x = 0; x < W; x++) {
      const t = Math.min(cone(x), 30), slope = cone(x + 1) - cone(x - 1);
      for (let y = Math.ceil(t); y < 30; y++) b.pset(x, y, rock[slope < 0 ? 2 : 1]);
    }
    const lava = [[160, 40, 30], [235, 96, 36], [255, 176, 64], [255, 236, 150]];
    for (let x = 59; x <= 65; x++) b.pset(x, Math.ceil(cone(x)), lava[3]);
    for (let y = 10; y < 30; y++) { const x = Math.round(60 - (y - 10) * 0.4 + Math.sin(y * 0.6)); b.pset(x, y, lava[y < 15 ? 3 : 2]); b.pset(x - 1, y, lava[1]); }
    ground(b, 30, R(350, 0.15, 0.07, 0.2), 1, 6);
    for (let x = 2; x < W; x += 9) { const y = 32 + (x * 7) % 6; b.pset(x, y, lava[1]); b.pset(x + 1, y, lava[2]); }
    P.mist(b, { x: 62, y: 6, w: 9, h: 8, below: 1, t: 0, T: 1, col: [64, 52, 60], strength: 0.9 });
    return b;
  },
  tundra() {
    const b = new P.Buf(W, H), air = [214, 226, 238];
    sky(b, R(210, 0.42, 0.62, 0.9), 26);
    const snow = R(212, 0.28, 0.7, 0.98), rock = R(222, 0.18, 0.3, 0.56);
    // Peaks: lit face left of the apex, shaded face right, jagged snow cap; the far range is hazed.
    const peak = (cx, top, hw, base, rk, sn) => {
      for (let y = top; y < base; y++) {
        const w = ((y - top) / (base - top)) * hw;
        for (let x = Math.round(cx - w); x <= Math.round(cx + w); x++) {
          const lit = x <= cx - (y - top) * 0.15;
          const capped = y - top < (base - top) * 0.38 + Math.round((P.noise(x * 0.5, 0, 3) - 0.5) * 3);
          b.pset(x, y, (capped ? sn : rk)[lit ? 2 : 1]);
        }
      }
    };
    for (const [cx, top, hw] of [[8, 8, 18], [40, 5, 20], [84, 7, 22], [116, 10, 16]]) peak(cx, top, hw, 28, haze(rock, air, 0.5), haze(snow, air, 0.3));
    for (const [cx, top, hw] of [[24, 12, 16], [62, 9, 19], [100, 13, 15]]) peak(cx, top, hw, 29, haze(rock, air, 0.15), snow);
    ground(b, 29, R(212, 0.25, 0.72, 0.98), 1, 4);
    const leaf = R(160, 0.3, 0.14, 0.4), bark = [60, 46, 42];
    for (const [x, h, base] of [[12, 14, 36], [20, 10, 35], [94, 15, 37], [103, 11, 36], [109, 8, 35]]) pine(b, x, base, h, leaf, bark, snow[3]);
    return b;
  },
  underground() {
    const b = new P.Buf(W, H), rock = R(262, 0.16, 0.08, 0.34);
    // Cave: darker toward the ceiling and the frame edges, a lit band where the crystals glow.
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const v = 0.62 - Math.abs(y - 26) / 34 - (Math.abs(x - 60) / 60) ** 2 * 0.35 + (P.fbm(x * 0.05, y * 0.1, 2, 31) - 0.5) * 0.22;
      b.pset(x, y, rock[P.band(v, 4, x, y, 0.3)]);
    }
    const spike = (x, w, len, down) => { for (let i = 0; i < len; i++) { const hw = Math.round(w * (1 - i / len)); for (let dx = -hw; dx <= hw; dx++) b.pset(x + dx, down ? i : H - 1 - i, rock[dx < 0 ? 2 : 1]); } };
    for (const [x, w, l] of [[8, 2, 9], [22, 1, 6], [41, 2, 11], [70, 1, 7], [88, 2, 10], [110, 1, 6]]) spike(x, w, l, true);
    for (const [x, w, l] of [[15, 2, 7], [62, 2, 8], [104, 2, 7]]) spike(x, w, l, false);
    const crystal = (x, base, h, cols) => {
      for (let y = base - h - 2; y <= base + 1; y++) for (let dx = -3; dx <= 3; dx++) if ((x + dx + y) % 2 === 0 && Math.abs(dx) + Math.abs(y - (base - h / 2)) < h * 0.8) b.pset(x + dx, y, P.mix(P.unpack(b.get(x + dx, y)), cols[1], 0.35));
      for (let i = 0; i < h; i++) { const hw = i > h - 3 ? 0 : 1; for (let dx = -hw; dx <= hw; dx++) b.pset(x + dx, base - i, cols[dx < 0 ? 3 : dx > 0 ? 1 : 2]); }
    };
    const cyan = R(188, 0.7, 0.3, 0.88), violet = R(280, 0.6, 0.32, 0.84);
    for (const [x, h, c] of [[28, 8, cyan], [32, 5, cyan], [50, 6, violet], [78, 9, cyan], [82, 5, violet], [95, 6, violet]]) crystal(x, 37, h, c);
    return b;
  },
};

module.exports = { BANNERS };

if (require.main === module) {
  const names = Object.keys(BANNERS);
  const out = names.map((n) => ({ n, buf: BANNERS[n]() }));
  const sheet = P.sheet([
    ...out.map(({ n, buf }) => ({ buf, label: `${n} 4x`, scale: 4 })),
    ...out.map(({ n, buf }) => ({ buf, label: `${n} 2x (as in panel)`, scale: 2 })),
  ], { cols: 3 });
  P.save(sheet, path.join(__dirname, "banners.png"));
  // The web app's copies: one 120x40 PNG per biome, shown with image-rendering: pixelated.
  const dir = path.join(__dirname, "../web/public/assets/biomes");
  require("fs").mkdirSync(dir, { recursive: true });
  for (const { n, buf } of out) P.save(buf, path.join(dir, `${n}.png`));
}
