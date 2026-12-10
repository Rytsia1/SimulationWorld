// Ambient map effects preview. Run: node art-preview/effects.js -> art-preview/effects.gif + effects.png
// Flames, smoke and glints are short seamless loops (loopNoise / phase cycles); clouds and the dragon move
// in-app every frame, so here they are composited on a real terrain crop over one 96-frame loop.
"use strict";
const path = require("path");
const fs = require("fs");
const P = require(path.join(process.env.USERPROFILE || "", ".claude/skills/codixel/core/pixel.js"));

const FLAME = [[96, 22, 34], [176, 44, 32], [236, 98, 36], [255, 172, 62], [255, 238, 156]];
const SMOKE = [76, 68, 78];
const SMOKE_NIGHT = [150, 142, 152]; // moonlit smoke, so plumes still read on the dark night terrain
const withAlpha = (rgb, a) => ((Math.round(a * 255) << 24) | (P.col(rgb) & 0xffffff)) >>> 0;

/** Flame loop: narrows as it rises, noise drifts upward, the free tip breaks up; hottest colours stay small at the base. */
function flameFrames(n = 8, w = 9, h = 14, seed = 5) {
  return Array.from({ length: n }, (_, t) => {
    const b = new P.Buf(w, h);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const hh = (h - 1 - y) / (h - 1), half = (w / 2) * Math.max(0.15, 1 - hh * 0.8);
      const dx = (x + 0.5 - w / 2) / half;
      const nz = P.loopNoise(x * 0.35, y * 0.3, t, n, -0.36, 2, seed);
      const v = 1.05 - hh * 1.1 - dx * dx * 0.7 + (nz - 0.5) * 1.3 * (0.3 + hh);
      if (v <= 0.06) continue;
      b.px[y * w + x] = P.col(FLAME[P.band(Math.min(1, v * 0.9), FLAME.length, x, y, 0.3)]);
    }
    return b;
  });
}

/** Smoke loop: thin at the source, widens and curls as it rises, see-through, fading out at the top. */
function smokeFrames(n = 12, w = 17, h = 30, seed = 9, col = SMOKE) {
  const alphas = [0.22, 0.42, 0.62];
  return Array.from({ length: n }, (_, t) => {
    const b = new P.Buf(w, h);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const hh = (h - 1 - y) / (h - 1), sway = (P.loopNoise(0.3, y * 0.08, t, n, -0.06, 1, seed + 3) - 0.5) * 6 * hh;
      const half = 1.5 + hh * (w / 2 - 2), dx = (x + 0.5 - w / 2 - sway) / half;
      const nz = P.loopNoise(x * 0.28, y * 0.18, t, n, -0.09, 2, seed);
      const v = 0.85 - dx * dx * 0.8 - Math.max(0, hh - 0.35) * 2.2 + (nz - 0.5) * 1.1 * (0.15 + hh);
      if (v <= 0.12) continue;
      b.px[y * w + x] = withAlpha(col, alphas[P.band(Math.min(1, v), 3, x, y, 0.3)]);
    }
    return b;
  });
}

/** Wave glint: a sparkle that grows and fades over 6 frames. */
function glintFrames() {
  const shapes = [[[2, 2]], [[2, 2], [1, 2], [3, 2]], [[2, 2], [1, 2], [3, 2], [2, 1], [2, 3]], [[2, 2], [1, 2], [3, 2], [0, 2], [4, 2], [2, 1], [2, 3]], [[2, 2], [1, 2], [3, 2]], [[2, 2]]];
  return shapes.map((pts, i) => {
    const b = new P.Buf(5, 5);
    for (const [x, y] of pts) b.px[y * 5 + x] = withAlpha(x === 2 && y === 2 ? [255, 255, 255] : [200, 244, 255], i === 0 || i === 5 ? 0.6 : 0.9);
    return b;
  });
}

/** Cumulus: puffs over a flat base; lit tops, a one-step darker base; plus its ground shadow (same mask). */
function cloudSprites() {
  const make = (w, h, puffs, seed) => {
    const cloud = new P.Buf(w, h), shadow = new P.Buf(w, h), base = h - 3;
    const lit = [252, 252, 248], mid = [226, 232, 240], dark = [190, 200, 218];
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      if (y > base) continue;
      let top = 1e9, inside = false;
      for (const [cx, cy, r] of puffs) {
        const wob = r + (P.noise(x * 0.4, y * 0.4, seed) - 0.5) * 1.2, dx = x - cx, dy = y - cy;
        if (dx * dx + dy * dy <= wob * wob) { inside = true; top = Math.min(top, cy - wob); }
      }
      if (!inside) continue;
      const c = y >= base - 1 ? dark : y - top < 2.5 ? lit : mid;
      cloud.px[y * w + x] = withAlpha(c, 0.88);
      shadow.px[y * w + x] = withAlpha([20, 30, 50], 0.2);
    }
    return { cloud, shadow };
  };
  return [
    make(34, 15, [[9, 9, 5], [16, 6, 6.5], [24, 8, 5.5], [28, 10, 3.5]], 3),
    make(24, 12, [[7, 7, 4], [13, 5, 5], [19, 8, 3.8]], 7),
    make(42, 16, [[8, 11, 4], [15, 8, 6], [24, 6, 7], [32, 9, 5.5], [37, 11, 3.5]], 11),
  ];
}

module.exports = { flameFrames, smokeFrames, glintFrames, cloudSprites };

if (require.main === module) {
  const { paintTerrain } = require("./terrain.js");
  const { S, PAL } = require("./sprites.js");
  const data = JSON.parse(fs.readFileSync(path.join(__dirname, "../output/sim_seed42_700y_web.json"), "utf8"));
  const meta = data.metadata ?? data, grid = meta.biomeGrid;
  const day = paintTerrain(grid, "light", meta.seed ?? 42);
  const ppt = day.ppt, PAD = day.PAD;
  const toBuf = (r) => { const b = new P.Buf(r.w, r.h); for (let i = 0; i < r.w * r.h; i++) b.px[i] = P.rgb(r.rgba[i * 4], r.rgba[i * 4 + 1], r.rgba[i * 4 + 2]); return b; };
  const map = toBuf(day);

  // Crop: 16x12 tiles around the volcano cluster, nudged toward the coast.
  const vol = day.glyphs.filter((g) => g.id === "volcano");
  const vx = vol.reduce((s, g) => s + g.x, 0) / vol.length, vy = vol.reduce((s, g) => s + g.y, 0) / vol.length;
  const CW = 16 * ppt, CH = 12 * ppt;
  const cx0 = Math.round((vx + PAD) * ppt - CW * 0.4), cy0 = Math.round((vy + PAD) * ppt - CH * 0.5);
  const base = P.crop(map, cx0, cy0, CW, CH);
  const inCrop = (g) => { const x = (g.x + PAD) * ppt - cx0, y = (g.y + PAD) * ppt - cy0; return x > 4 && y > 20 && x < CW - 4 && y < CH - 2 ? [x, y] : null; };
  const volcanoes = vol.map(inCrop).filter(Boolean).slice(0, 6);

  // Coast glint spots: water pixels with land 3..7 px away.
  const isWater = (c) => { const [r, g, b] = P.unpack(c); return b > r + 40 && b > g - 10; };
  const spots = [];
  const rnd = P.rng(4);
  for (let k = 0; k < 4000 && spots.length < 16; k++) {
    const x = 3 + Math.floor(rnd() * (CW - 6)), y = 3 + Math.floor(rnd() * (CH - 6));
    if (!isWater(base.get(x, y))) continue;
    let near = 99;
    for (let d = 3; d <= 7 && near === 99; d++) for (const [dx, dy] of [[d, 0], [-d, 0], [0, d], [0, -d]]) if (!isWater(base.get(x + dx, y + dy))) near = d;
    if (near < 99 && !spots.some(([sx, sy]) => Math.abs(sx - x) + Math.abs(sy - y) < 10)) spots.push([x, y, Math.floor(rnd() * 24)]);
  }

  const flames = flameFrames(), smoke = smokeFrames(), glint = glintFrames(), clouds = cloudSprites();
  const spriteBuf = (grid, banner = [200, 60, 60]) => { const b = new P.Buf(grid[0].length, grid.length); grid.forEach((row, y) => [...row].forEach((ch, x) => { if (ch !== ".") b.pset(x, y, ch === "B" ? banner : ch === "b" ? banner.map((c) => c * 0.6) : PAL[ch]); })); return b; };
  const blit = (dst, src, x, y, flip = false) => {
    x = Math.round(x); y = Math.round(y);
    for (let j = 0; j < src.h; j++) for (let i = 0; i < src.w; i++) {
      const c = src.px[j * src.w + (flip ? src.w - 1 - i : i)], a = (c >>> 24) / 255;
      if (a <= 0) continue;
      const X = x + i, Y = y + j;
      if (X < 0 || Y < 0 || X >= dst.w || Y >= dst.h) continue;
      dst.px[Y * dst.w + X] = a >= 0.99 ? c : P.col(P.mix(P.unpack(dst.px[Y * dst.w + X]), P.unpack(c), a));
    }
  };

  // A burning city on land west of the volcanoes.
  let city = null;
  for (let x = 20; x < CW / 2 && !city; x += 4) for (let y = CH - 30; y > 30 && !city; y -= 4) {
    let land = true;
    for (let dy = -12; dy <= 12 && land; dy += 3) for (let dx = -12; dx <= 12; dx += 3) if (isWater(base.get(x + dx, y + dy))) { land = false; break; }
    if (land) city = [x, y];
  }
  const cityBuf = spriteBuf(S.city_human[0]), battle = S.battle.map((g) => spriteBuf(g));
  const dragon = S.dragon.map((g) => spriteBuf(g));
  const N = 96, frames = [];
  const [ox, oy] = volcanoes[0] ?? [CW * 0.6, CH * 0.5];
  for (let f = 0; f < N; f++) {
    const b = new P.Buf(CW, CH);
    b.px.set(base.px);
    // Coast glints: each spot sparkles for 6 frames of its own 24-frame cycle.
    for (const [x, y, ph] of spots) { const k = (f + ph) % 24; if (k < 6) blit(b, glint[k], x - 2, y - 2); }
    // Volcano smoke, each plume on its own phase.
    volcanoes.forEach(([x, y], i) => blit(b, smoke[(f + i * 5) % 12], x - 8, y - 7 - 30 + 2));
    // Burning city: smoke behind, sprite, flames in front, crossed swords above.
    if (city) {
      const [x, y] = city;
      blit(b, smoke[(f + 3) % 12], x - 8, y - 44);
      blit(b, cityBuf, x - 12, y - 12);
      blit(b, flames[f % 8], x - 9, y - 6);
      blit(b, flames[(f + 3) % 8], x + 2, y - 3);
      blit(b, flames[(f + 6) % 8], x - 3, y + 1);
      blit(b, battle[Math.floor(f / 3) % 2], x - 8, y - 30);
    }
    // Dragon circling the volcano: one lap per loop; shadow on the ground below it.
    const a = (f / N) * Math.PI * 2, dxp = Math.cos(a) * 46, dyp = Math.sin(a) * 26;
    const facingLeft = -Math.sin(a) < 0;
    for (let i = -6; i <= 6; i++) for (let j = -2; j <= 2; j++) if ((i * i) / 36 + (j * j) / 4 <= 1) { const X = Math.round(ox + dxp + i), Y = Math.round(oy + dyp + 14 + j); if (X >= 0 && Y >= 0 && X < CW && Y < CH) b.px[Y * CW + X] = P.col(P.mix(P.unpack(b.px[Y * CW + X]), [20, 30, 40], 0.25)); }
    blit(b, dragon[Math.floor(f / 3) % 2], ox + dxp - 8, oy + dyp - 8, facingLeft);
    // Clouds: wrap across the crop exactly once per loop (2 px per frame); shadows offset down-right.
    [[0, 6, 0], [70, 60, 1], [130, 24, 2]].forEach(([x0, y, k]) => {
      const x = ((x0 + f * (CW / N)) % CW) - 8;
      for (const sx of [x, x - CW]) { blit(b, clouds[k].shadow, sx + 8, y + 18); blit(b, clouds[k].cloud, sx, y); }
    });
    frames.push(b);
  }

  // Motion check: share of pixels changing per frame, and the seam between the last and first frame.
  const changed = (A, B) => { let n = 0; for (let i = 0; i < A.px.length; i++) if (A.px[i] !== B.px[i]) n++; return n / A.px.length; };
  const ch = frames.map((fr, i) => changed(fr, frames[(i + 1) % N]));
  console.log("crop", CW, "x", CH, "volcanoes", volcanoes.length, "city", city, "glint spots", spots.length);
  console.log("changed px per frame: mean", (ch.reduce((s, v) => s + v, 0) / N * 100).toFixed(1) + "%", "max", (Math.max(...ch) * 100).toFixed(1) + "%", "loop seam", (changed(frames[N - 1], frames[0]) * 100).toFixed(1) + "%");

  fs.writeFileSync(path.join(__dirname, "effects.gif"), P.gif(frames, { delay: 100, scale: 2 }));
  const zoomStrip = (strip, label, s) => ({ buf: P.pack(strip, { cols: strip.length, pad: 2 }), label, scale: s });
  const sheet = P.sheet([
    { buf: frames[0], label: "frame 0", scale: 2 }, { buf: frames[1], label: "frame 1", scale: 2 },
    { buf: frames[2], label: "frame 2", scale: 2 }, { buf: frames[3], label: "frame 3", scale: 2 },
    { buf: frames[N - 1], label: "last frame", scale: 2 }, { buf: frames[48], label: "frame 48", scale: 2 },
    zoomStrip(flames, "flame loop 8 frames", 6), zoomStrip(smoke, "smoke loop 12 frames", 5),
    zoomStrip(glint, "glint 6 frames", 8), { buf: P.sheet(clouds.map((c, i) => ({ buf: c.cloud, label: `cloud ${i + 1}`, scale: 4 })), { cols: 3 }), label: "clouds", scale: 1 },
  ], { cols: 2 });
  P.save(sheet, path.join(__dirname, "effects.png"));

  // The web app's copies: horizontal frame strips (no padding) and the clouds with their shadows.
  const dir = path.join(__dirname, "../web/public/assets/fx");
  fs.mkdirSync(dir, { recursive: true });
  P.save(P.pack(flames, { cols: flames.length, pad: 0 }), path.join(dir, "flame.png"));
  P.save(P.pack(smoke, { cols: smoke.length, pad: 0 }), path.join(dir, "smoke.png"));
  const smokeNight = smokeFrames(12, 17, 30, 9, SMOKE_NIGHT);
  P.save(P.pack(smokeNight, { cols: smokeNight.length, pad: 0 }), path.join(dir, "smoke-night.png"));
  P.save(P.pack(glint, { cols: glint.length, pad: 0 }), path.join(dir, "glint.png"));
  clouds.forEach((c, i) => { P.save(c.cloud, path.join(dir, `cloud${i}.png`)); P.save(c.shadow, path.join(dir, `cloud${i}-shadow.png`)); });
  console.log("fx strips:", fs.readdirSync(dir).join(" "), "| flame", flames[0].w, "x", flames[0].h, "smoke", smoke[0].w, "x", smoke[0].h, "clouds", clouds.map((c) => `${c.cloud.w}x${c.cloud.h}`).join(" "));
}
