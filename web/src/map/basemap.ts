import type { BiomeGridData, ThemeMode } from '../data/types';
import { hash2, valueNoise } from './geometry';
import { STAMPS, TERRAIN } from './terrainData';
import { atlasPalette, rgb, type RGB } from './theme';

/** Tiles of open sea drawn around the map so its rectangle edge disappears. */
export const BASEMAP_PAD = 6;

export interface Basemap {
  canvas: HTMLCanvasElement;
  /** Pixels per tile in `canvas`. */
  ppt: number;
  /** Land alpha mask covering exactly the map (no padding), for clipping realm fills. */
  landMask: HTMLCanvasElement;
  /** Volcano crater tops, in map units (screen = t.ox + x * t.scale), for ambient smoke and dragon circling. */
  volcanoes: Array<[number, number]>;
  /** Sea points just off the coast, in map units, for ambient wave glints. */
  coast: Array<[number, number]>;
}

interface BasemapInput {
  grid: BiomeGridData | null | undefined;
  width: number;
  height: number;
  dangerCorridorX: number;
  seed: number;
}

const B36 = (ch: string) => parseInt(ch, 36) || 0;

function fallbackGrid(width: number, height: number): BiomeGridData {
  return { width, height, rows: Array.from({ length: height }, () => '.'.repeat(width)), legend: {} };
}

function makeCanvas(w: number, h: number): HTMLCanvasElement {
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  return c;
}

const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map((v) => (v + 0.5) / 16);
const bayer = (x: number, y: number) => BAYER[((y & 3) << 2) | (x & 3)];

/** 0..1 -> one of n flat colour bands; only a strip `w` (fraction of a band) around each band edge is dithered. */
function band(v: number, n: number, x: number, y: number, w = 0.35): number {
  const s = Math.max(0, Math.min(0.99999, v)) * n;
  const k = Math.floor(s);
  const f = s - k;
  if (k > 0 && f < w / 2 && bayer(x, y) < 0.5 - f / w) return k - 1;
  if (k < n - 1 && f > 1 - w / 2 && bayer(x, y) < 0.5 - (1 - f) / w) return k + 1;
  return k;
}

const mix = (a: RGB, b: RGB, u: number): RGB => [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u];

/**
 * Paint the static pixel-art atlas once per dataset + theme: ragged pixel biome borders in flat hue-shifted bands,
 * stepped sea depth, a sand rim with foam on the coast, the Ash Corridor hatch (land only), rivers, lakes and
 * pixel stamps for trees, mountains, volcanoes and hills. One canvas pixel is one art pixel.
 */
export function buildBasemap(input: BasemapInput, theme: ThemeMode): Basemap {
  const grid = input.grid ?? fallbackGrid(input.width, input.height);
  const pal = atlasPalette(theme);
  const T = TERRAIN[theme === 'dark' ? 'dark' : 'light'];
  const seed = input.seed | 0;
  const P = BASEMAP_PAD;
  const W = grid.width;
  const H = grid.height;
  const GW = W + P * 2;
  const GH = H + P * 2;
  // 12 art pixels per tile (fewer on huge maps); the map canvas shows them unsmoothed when zoomed in.
  const ppt = Math.max(8, Math.min(12, Math.floor(2520 / Math.max(GW, GH))));
  const CW = GW * ppt;
  const CH = GH * ppt;

  // ---- Per-tile fields on the padded grid --------------------------------------------------------
  const N = GW * GH;
  const land = new Float32Array(N);
  const elev = new Float32Array(N);
  const code: Array<string | null> = new Array(N).fill(null);
  for (let y = 0; y < H; y++) {
    const row = grid.rows[y] ?? '';
    const erow = grid.elevationRows?.[y];
    for (let x = 0; x < W; x++) {
      const i = (y + P) * GW + x + P;
      const c = row[x] ?? '~';
      if (c === '~') continue;
      land[i] = 1;
      code[i] = T.biome[c] ? c : '.';
      elev[i] = erow ? B36(erow[x]) / 35 : 0.4;
    }
  }

  // Tent-blurred land field: its 0.5 contour is a smooth coastline instead of tile stair-steps.
  const mask = new Float32Array(N);
  for (let y = 1; y < GH - 1; y++) {
    for (let x = 1; x < GW - 1; x++) {
      let s = 0;
      for (let dy = -1; dy <= 1; dy++) {
        for (let dx = -1; dx <= 1; dx++) s += land[(y + dy) * GW + x + dx] * (dx ? 1 : 2) * (dy ? 1 : 2);
      }
      mask[y * GW + x] = s / 16;
    }
  }

  // Chamfer distance (in tiles) from the nearest land tile, for sea depth.
  const dist = new Float32Array(N);
  for (let i = 0; i < N; i++) dist[i] = land[i] ? 0 : 1e9;
  const relax = (i: number, j: number, w: number) => {
    if (dist[j] + w < dist[i]) dist[i] = dist[j] + w;
  };
  for (let y = 0; y < GH; y++) {
    for (let x = 0; x < GW; x++) {
      const i = y * GW + x;
      if (x > 0) relax(i, i - 1, 1);
      if (y > 0) {
        relax(i, i - GW, 1);
        if (x > 0) relax(i, i - GW - 1, 1.414);
        if (x < GW - 1) relax(i, i - GW + 1, 1.414);
      }
    }
  }
  for (let y = GH - 1; y >= 0; y--) {
    for (let x = GW - 1; x >= 0; x--) {
      const i = y * GW + x;
      if (x < GW - 1) relax(i, i + 1, 1);
      if (y < GH - 1) {
        relax(i, i + GW, 1);
        if (x < GW - 1) relax(i, i + GW + 1, 1.414);
        if (x > 0) relax(i, i + GW - 1, 1.414);
      }
    }
  }
  for (let i = 0; i < N; i++) if (dist[i] > 40) dist[i] = 40;

  // Hillshade (light from the north-west), per tile, interpolated per pixel.
  const shade = new Float32Array(N);
  for (let y = 1; y < GH - 1; y++) {
    for (let x = 1; x < GW - 1; x++) {
      const i = y * GW + x;
      if (!land[i]) continue;
      const e = (j: number) => (land[j] ? elev[j] : elev[i]);
      const nw = e(i - GW - 1) + e(i - GW) + e(i - 1);
      const se = e(i + GW + 1) + e(i + GW) + e(i + 1);
      shade[i] = Math.max(-0.28, Math.min(0.22, (nw - se) * 0.9));
    }
  }

  // Bilinear lookup tables: tile-centre sampling per column / row.
  const i0x = new Int32Array(CW);
  const txs = new Float32Array(CW);
  for (let p = 0; p < CW; p++) {
    const f = Math.max(0, Math.min(GW - 1.0001, (p + 0.5) / ppt - 0.5));
    i0x[p] = Math.min(GW - 2, Math.floor(f));
    txs[p] = f - i0x[p];
  }
  const i0y = new Int32Array(CH);
  const tys = new Float32Array(CH);
  for (let p = 0; p < CH; p++) {
    const f = Math.max(0, Math.min(GH - 1.0001, (p + 0.5) / ppt - 0.5));
    i0y[p] = Math.min(GH - 2, Math.floor(f));
    tys[p] = f - i0y[p];
  }
  const lerp4 = (arr: Float32Array, px: number, py: number) => {
    const a = i0y[py] * GW + i0x[px];
    const tx = txs[px];
    const ty = tys[py];
    return arr[a] * (1 - tx) * (1 - ty) + arr[a + 1] * tx * (1 - ty) + arr[a + GW] * (1 - tx) * ty + arr[a + GW + 1] * tx * ty;
  };

  // ---- Pass 1: land / sea per pixel (noisy 0.5 contour of the blurred land field) ------------------
  const isLandPx = new Uint8Array(CW * CH);
  for (let py = 0; py < CH; py++) {
    const v = (py + 0.5) / ppt;
    for (let px = 0; px < CW; px++) {
      const u = (px + 0.5) / ppt;
      let m = lerp4(mask, px, py);
      if (m > 0.15 && m < 0.85) m += (valueNoise(u, v, 1.7, seed) - 0.5) * 0.22 + (valueNoise(u, v, 4.1, seed + 1) - 0.5) * 0.08;
      isLandPx[py * CW + px] = m >= 0.5 ? 1 : 0;
    }
  }

  // Pixel distance (1..3) to the other side of the coast, 0 when farther: sand rim on land, foam at sea.
  const coastD = new Uint8Array(CW * CH);
  for (let py = 0; py < CH; py++) {
    for (let px = 0; px < CW; px++) {
      const i = py * CW + px;
      const me = isLandPx[i];
      for (let k = 1; k <= 3 && !coastD[i]; k++) {
        if (
          (px + k < CW && isLandPx[i + k] !== me) ||
          (px - k >= 0 && isLandPx[i - k] !== me) ||
          (py + k < CH && isLandPx[i + k * CW] !== me) ||
          (py - k >= 0 && isLandPx[i - k * CW] !== me)
        ) {
          coastD[i] = k;
        }
      }
    }
  }

  // ---- Pass 2: colour ----------------------------------------------------------------------------
  const canvas = makeCanvas(CW, CH);
  const ctx = canvas.getContext('2d')!;
  const img = ctx.createImageData(CW, CH);
  const out = img.data;
  const corridorU = input.dangerCorridorX + P;
  const sandW = ppt >= 10 ? 2 : 1;
  for (let py = 0; py < CH; py++) {
    const v = (py + 0.5) / ppt;
    for (let px = 0; px < CW; px++) {
      const u = (px + 0.5) / ppt;
      const i = py * CW + px;
      const cd = coastD[i];
      let col: RGB;
      if (isLandPx[i]) {
        // Biome of the tile under a noise-warped sample point, so borders are organic instead of tile squares.
        const wu = u + (valueNoise(u, v, 0.9, seed + 31) - 0.5) * 1.2 + (valueNoise(u, v, 2.7, seed + 32) - 0.5) * 0.35;
        const wv = v + (valueNoise(u, v, 0.9, seed + 33) - 0.5) * 1.2 + (valueNoise(u, v, 2.7, seed + 34) - 0.5) * 0.35;
        const tx = Math.floor(wu);
        const ty = Math.floor(wv);
        const tj = ty * GW + tx;
        let best = tx >= 0 && ty >= 0 && tx < GW && ty < GH && land[tj] ? code[tj] : null;
        if (!best) {
          // Warp landed on sea: take the heaviest land tile of the bilinear corners.
          const a = i0y[py] * GW + i0x[px];
          const fx = txs[px];
          const fy = tys[py];
          let bw = -1;
          for (const [j, w] of [[a, (1 - fx) * (1 - fy)], [a + 1, fx * (1 - fy)], [a + GW, (1 - fx) * fy], [a + GW + 1, fx * fy]]) {
            if (land[j] && w > bw) {
              bw = w;
              best = code[j];
            }
          }
        }
        const ramp = T.biome[best ?? '.'];
        const val = 0.55 + lerp4(shade, px, py) * 1.7 + (valueNoise(u, v, 0.45, seed + 21) - 0.5) * 0.3 + (valueNoise(u, v, 1.6, seed + 22) - 0.5) * 0.1;
        col = ramp[band(val, 4, px, py)];
        if (cd && cd <= sandW && best !== 'T') col = T.sand[cd === 1 ? 0 : 1];
        // Ash Corridor: a faint diagonal hatch on land only.
        if (u >= corridorU && (((px - py) % 12) + 12) % 12 === 0) col = mix(col, pal.corridor, 0.26);
      } else {
        // Depth from coast distance, wobbled by noise so the bands read as seabed, not even rings.
        const dd = lerp4(dist, px, py);
        const edge = Math.min(u, GW - u, v, GH - v);
        let t = Math.min(1, Math.max(0, (dd + (valueNoise(u, v, 0.55, seed + 41) - 0.5) * 1.6 - 0.3) / 4.5));
        t = Math.max(t, 1 - Math.min(1, edge / 3));
        col = T.water[band(t, 4, px, py)];
        if (cd === 1) col = mix(col, T.foam, 0.8);
        else if (cd === 2 && (px + py) % 2 === 0) col = mix(col, T.foam, 0.35);
      }
      const o = i * 4;
      out[o] = col[0];
      out[o + 1] = col[1];
      out[o + 2] = col[2];
      out[o + 3] = 255;
    }
  }
  ctx.putImageData(img, 0, 0);

  // ---- Vector pass (tile units): lakes and rivers -----------------------------------------------
  ctx.save();
  ctx.scale(ppt, ppt);
  ctx.translate(P, P);
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  const px1 = 1 / ppt;

  for (const lake of grid.lakes ?? []) {
    const [lx, ly] = lake.center;
    const rad = Math.max(0.55, Math.sqrt(lake.tileCount / Math.PI) * 0.85);
    const pts: Array<[number, number]> = [];
    for (let k = 0; k < 10; k++) {
      const ang = (k / 10) * Math.PI * 2;
      const rr2 = rad * (0.78 + hash2(lake.id, k, seed) * 0.4);
      pts.push([lx + 0.5 + Math.cos(ang) * rr2, ly + 0.5 + Math.sin(ang) * rr2 * 0.8]);
    }
    ctx.beginPath();
    const mid = (p: [number, number], q: [number, number]) => [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2] as const;
    const s0 = mid(pts[9], pts[0]);
    ctx.moveTo(s0[0], s0[1]);
    for (let k = 0; k < 10; k++) {
      const m2 = mid(pts[k], pts[(k + 1) % 10]);
      ctx.quadraticCurveTo(pts[k][0], pts[k][1], m2[0], m2[1]);
    }
    ctx.closePath();
    ctx.fillStyle = rgb(T.water[1]);
    ctx.fill();
    ctx.strokeStyle = rgb(T.water[0]);
    ctx.lineWidth = px1 * 1.3;
    ctx.stroke();
  }

  for (const river of grid.rivers ?? []) {
    const pts = river.points.map(([x, y]) => [x + 0.5, y + 0.5] as [number, number]);
    if (pts.length < 2) continue;
    // Catmull-Rom resample for a smooth, tapering stroke.
    const smooth: Array<[number, number]> = [];
    for (let k = 0; k < pts.length - 1; k++) {
      const p0 = pts[Math.max(0, k - 1)];
      const p1 = pts[k];
      const p2 = pts[k + 1];
      const p3 = pts[Math.min(pts.length - 1, k + 2)];
      for (let s = 0; s < 4; s++) {
        const t = s / 4;
        const t2 = t * t;
        const t3 = t2 * t;
        const f = (a0: number, a1: number, a2: number, a3: number) =>
          0.5 * (2 * a1 + (-a0 + a2) * t + (2 * a0 - 5 * a1 + 4 * a2 - a3) * t2 + (-a0 + 3 * a1 - 3 * a2 + a3) * t3);
        smooth.push([f(p0[0], p1[0], p2[0], p3[0]), f(p0[1], p1[1], p2[1], p3[1])]);
      }
    }
    smooth.push(pts[pts.length - 1]);
    const maxW = Math.min(4.2, 1.4 + river.discharge * 0.14) * (ppt / 24);
    ctx.strokeStyle = pal.river;
    for (let k = 1; k < smooth.length; k++) {
      ctx.lineWidth = Math.max(1, 0.8 + (maxW - 0.8) * (k / smooth.length)) * px1;
      ctx.beginPath();
      ctx.moveTo(smooth[k - 1][0], smooth[k - 1][1]);
      ctx.lineTo(smooth[k][0], smooth[k][1]);
      ctx.stroke();
    }
  }
  ctx.restore();

  // ---- Pixel stamps: trees, mountains, volcanoes, hills (thinned on a coarse grid, back to front) --
  type StampId = keyof typeof STAMPS;
  type Glyph = { id: StampId; x: number; y: number };
  const glyphs: Glyph[] = [];
  const buckets = new Map<number, Array<[number, number]>>();
  const fits = (x: number, y: number, minD: number) => {
    const bx = Math.floor(x);
    const by = Math.floor(y);
    for (let dy = -2; dy <= 2; dy++) {
      for (let dx = -2; dx <= 2; dx++) {
        for (const [qx, qy] of buckets.get((by + dy) * 10007 + bx + dx) ?? []) {
          if (Math.hypot(qx - x, qy - y) < minD) return false;
        }
      }
    }
    return true;
  };
  const place = (g: Glyph) => {
    glyphs.push(g);
    const key = Math.floor(g.y) * 10007 + Math.floor(g.x);
    const list = buckets.get(key);
    if (list) list.push([g.x, g.y]);
    else buckets.set(key, [[g.x, g.y]]);
  };
  const lf = grid.landformRows;
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      if (lf?.[y]?.[x] !== 'M') continue;
      const gx = x + 0.5 + (hash2(x, y, seed + 3) - 0.5) * 0.4;
      const gy = y + 0.5 + (hash2(x, y, seed + 4) - 0.5) * 0.3;
      const id: StampId = grid.rows[y]?.[x] === 'V' ? 'volcano' : hash2(x, y, seed + 5) < 0.6 ? 'mountainA' : 'mountainB';
      if (fits(gx, gy, 1.15)) place({ id, x: gx, y: gy });
    }
  }
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      if (lf?.[y]?.[x] !== 'H') continue;
      const gx = x + 0.5 + (hash2(x, y, seed + 6) - 0.5) * 0.5;
      const gy = y + 0.5;
      if (fits(gx, gy, 1.6)) place({ id: 'hill', x: gx, y: gy });
    }
  }
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      if (grid.rows[y]?.[x] !== 'F') continue;
      for (let k = 0; k < 2; k++) {
        const gx = x + 0.2 + hash2(x * 3 + k, y, seed + 8) * 0.6;
        const gy = y + 0.25 + hash2(x, y * 3 + k, seed + 9) * 0.6;
        const r = hash2(x + k, y, seed);
        if (fits(gx, gy, 0.85)) place({ id: r < 0.45 ? 'pineA' : r < 0.75 ? 'pineB' : 'oak', x: gx, y: gy });
      }
    }
  }
  glyphs.sort((a, b) => a.y - b.y);
  const simg = ctx.getImageData(0, 0, CW, CH);
  const sp = simg.data;
  for (const g of glyphs) {
    const rows = STAMPS[g.id];
    const h = rows.length;
    const w = rows[0].length;
    const ox = Math.round((g.x + P) * ppt - w / 2);
    const oy = Math.round((g.y + P) * ppt - h * 0.75);
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const ch = rows[y][x];
        if (ch === '.') continue;
        const X = ox + x;
        const Y = oy + y;
        if (X < 0 || Y < 0 || X >= CW || Y >= CH) continue;
        const o = (Y * CW + X) * 4;
        if (ch === 'L' || ch === 'D') {
          const k = ch === 'L' ? 1.14 : 0.8;
          sp[o] *= k;
          sp[o + 1] *= k;
          sp[o + 2] *= k;
        } else {
          const c = T.stamp[ch];
          sp[o] = c[0];
          sp[o + 1] = c[1];
          sp[o + 2] = c[2];
        }
      }
    }
  }
  ctx.putImageData(simg, 0, 0);

  // Ambient anchors: crater tops (row 1 of the stamp) and a sparse sample of sea pixels 3 px off the coast.
  const vh = STAMPS.volcano.length;
  const volcanoes = glyphs.filter((g) => g.id === 'volcano').map((g) => [g.x, g.y - (vh * 0.75 - 1) / ppt] as [number, number]);
  const coast: Array<[number, number]> = [];
  for (let py = 0; py < CH; py++) {
    for (let px = 0; px < CW; px++) {
      const i = py * CW + px;
      if (isLandPx[i] || coastD[i] !== 3 || hash2(px, py, seed + 51) > 0.6 / ppt) continue;
      coast.push([(px + 0.5) / ppt - P, (py + 0.5) / ppt - P]);
    }
  }

  // Land mask (map area only) at 6 px per tile, for clipping political fills.
  const MS = 6;
  const landMask = makeCanvas(W * MS, H * MS);
  const mctx = landMask.getContext('2d')!;
  const mimg = mctx.createImageData(W * MS, H * MS);
  for (let y = 0; y < H * MS; y++) {
    const py = Math.min(CH - 1, Math.floor((P + (y + 0.5) / MS) * ppt));
    for (let x = 0; x < W * MS; x++) {
      const pxl = Math.min(CW - 1, Math.floor((P + (x + 0.5) / MS) * ppt));
      mimg.data[(y * W * MS + x) * 4 + 3] = isLandPx[py * CW + pxl] ? 255 : 0;
    }
  }
  mctx.putImageData(mimg, 0, 0);

  return { canvas, ppt, landMask, volcanoes, coast };
}

/** Screen-space backdrop under the basemap: deep sea. */
export function drawBackdrop(ctx: CanvasRenderingContext2D, w: number, h: number, theme: ThemeMode): void {
  const pal = atlasPalette(theme);
  ctx.fillStyle = rgb(pal.seaDeep);
  ctx.fillRect(0, 0, w, h);
}

export function drawVignette(ctx: CanvasRenderingContext2D, w: number, h: number, theme: ThemeMode): void {
  const pal = atlasPalette(theme);
  const g = ctx.createRadialGradient(w / 2, h / 2, Math.min(w, h) * 0.45, w / 2, h / 2, Math.hypot(w, h) * 0.62);
  g.addColorStop(0, 'rgba(0,0,0,0)');
  g.addColorStop(1, pal.vignette);
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, w, h);
}
