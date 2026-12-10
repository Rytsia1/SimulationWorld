import type { BiomeGridData, ThemeMode } from '../data/types';
import { hash2, valueNoise } from './geometry';
import { atlasPalette, rgb, type RGB } from './theme';

/** Tiles of open sea drawn around the map so its rectangle edge disappears. */
export const BASEMAP_PAD = 6;

export interface Basemap {
  canvas: HTMLCanvasElement;
  /** Pixels per tile in `canvas`. */
  ppt: number;
  /** Land alpha mask covering exactly the map (no padding), for clipping realm fills. */
  landMask: HTMLCanvasElement;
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

/**
 * Paint the static atlas once per dataset + theme: smooth coastlines, blended biomes, hillshade,
 * sea depth with coastal ripples, the Ash Corridor hatch (land only), rivers, lakes and relief glyphs.
 */
export function buildBasemap(input: BasemapInput, theme: ThemeMode): Basemap {
  const grid = input.grid ?? fallbackGrid(input.width, input.height);
  const pal = atlasPalette(theme);
  const seed = input.seed | 0;
  const P = BASEMAP_PAD;
  const W = grid.width;
  const H = grid.height;
  const GW = W + P * 2;
  const GH = H + P * 2;
  // High-resolution atlas canvas (up to ~2520px on 240x240, 24 ppt on 60x60) for crisp coastlines & rivers.
  const ppt = Math.max(10, Math.min(24, Math.floor(2520 / Math.max(GW, GH))));
  const CW = GW * ppt;
  const CH = GH * ppt;

  // ---- Per-tile fields on the padded grid --------------------------------------------------------
  const N = GW * GH;
  const land = new Float32Array(N);
  const elev = new Float32Array(N);
  const col = new Float32Array(N * 3);
  const fallback = pal.biome['.'];
  for (let y = 0; y < H; y++) {
    const row = grid.rows[y] ?? '';
    const erow = grid.elevationRows?.[y];
    for (let x = 0; x < W; x++) {
      const i = (y + P) * GW + x + P;
      const code = row[x] ?? '~';
      if (code === '~') continue;
      land[i] = 1;
      elev[i] = erow ? B36(erow[x]) / 35 : 0.4;
      const c: RGB = pal.biome[code] ?? fallback;
      col[i * 3] = c[0];
      col[i * 3 + 1] = c[1];
      col[i * 3 + 2] = c[2];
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

  // Chamfer distance (in tiles) from the nearest land tile, for sea depth and ripple bands.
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

  // Hillshade (light from the north-west) and paper stains, per tile, interpolated per pixel.
  const shade = new Float32Array(N);
  const stain = new Float32Array(N);
  for (let y = 0; y < GH; y++) {
    for (let x = 0; x < GW; x++) {
      const i = y * GW + x;
      stain[i] = valueNoise(x, y, 0.32, seed + 7);
      if (!land[i] || x === 0 || y === 0 || x === GW - 1 || y === GH - 1) continue;
      const e = (j: number) => (land[j] ? elev[j] : elev[i]);
      const nw = e(i - GW - 1) + e(i - GW) + e(i - 1);
      const se = e(i + GW + 1) + e(i + GW) + e(i + 1);
      shade[i] = Math.max(-0.28, Math.min(0.22, (nw - se) * 0.9));
    }
  }

  // ---- Pixel pass ---------------------------------------------------------------------------------
  const canvas = makeCanvas(CW, CH);
  const ctx = canvas.getContext('2d')!;
  const img = ctx.createImageData(CW, CH);
  const px = img.data;
  const isLandPx = new Uint8Array(CW * CH);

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

  const corridorU = input.dangerCorridorX + P;
  const rippleW = 0.75 / ppt;
  const [sr, sg, sb] = pal.seaShallow;
  const [dr, dg, db] = pal.seaDeep;
  const [rr, rg, rb] = pal.ripple;
  const [cr, cg, cb] = pal.corridor;

  for (let py = 0; py < CH; py++) {
    const y0 = i0y[py];
    const ty = tys[py];
    const v = (py + 0.5) / ppt;
    const edgeY = Math.min(v, GH - v);
    for (let pxl = 0; pxl < CW; pxl++) {
      const x0 = i0x[pxl];
      const tx = txs[pxl];
      const a = y0 * GW + x0;
      const b = a + 1;
      const c = a + GW;
      const d = c + 1;
      const wa = (1 - tx) * (1 - ty);
      const wb = tx * (1 - ty);
      const wc = (1 - tx) * ty;
      const wd = tx * ty;
      const u = (pxl + 0.5) / ppt;

      let m = mask[a] * wa + mask[b] * wb + mask[c] * wc + mask[d] * wd;
      if (m > 0.15 && m < 0.85) {
        m += (valueNoise(u, v, 1.7, seed) - 0.5) * 0.22 + (valueNoise(u, v, 4.1, seed + 1) - 0.5) * 0.08;
      }
      const st = stain[a] * wa + stain[b] * wb + stain[c] * wc + stain[d] * wd;
      let R: number;
      let G: number;
      let Bc: number;
      const o = (py * CW + pxl) * 4;

      if (m >= 0.5) {
        isLandPx[py * CW + pxl] = 1;
        // Blend only land tiles so sea never muddies the coast colour.
        const la = land[a] * wa;
        const lb = land[b] * wb;
        const lc = land[c] * wc;
        const ld = land[d] * wd;
        const lw = la + lb + lc + ld;
        if (lw > 0) {
          R = (col[a * 3] * la + col[b * 3] * lb + col[c * 3] * lc + col[d * 3] * ld) / lw;
          G = (col[a * 3 + 1] * la + col[b * 3 + 1] * lb + col[c * 3 + 1] * lc + col[d * 3 + 1] * ld) / lw;
          Bc = (col[a * 3 + 2] * la + col[b * 3 + 2] * lb + col[c * 3 + 2] * lc + col[d * 3 + 2] * ld) / lw;
        } else {
          [R, G, Bc] = fallback;
        }
        const sh = 1 + (shade[a] * wa + shade[b] * wb + shade[c] * wc + shade[d] * wd) + (st - 0.5) * 0.08;
        R *= sh;
        G *= sh;
        Bc *= sh;
        if (u >= corridorU) {
          // Ash Corridor: faint tint + diagonal hatch, on land only.
          const hatch = (((pxl - py) % 12) + 12) % 12 < 1.2 ? 0.26 : 0.05;
          R += (cr - R) * hatch;
          G += (cg - G) * hatch;
          Bc += (cb - Bc) * hatch;
        } else if (u > corridorU - 1 / ppt - 0.04 && py % 10 < 6) {
          R += (cr - R) * 0.8;
          G += (cg - G) * 0.8;
          Bc += (cb - Bc) * 0.8;
        }
      } else {
        const dd = dist[a] * wa + dist[b] * wb + dist[c] * wc + dist[d] * wd;
        const edge = Math.min(u, GW - u, edgeY);
        let t = Math.min(1, Math.max(0, (dd - 0.4) / 6.5));
        t = t * t * (3 - 2 * t);
        t = Math.max(t, 1 - Math.min(1, edge / 3));
        R = sr + (dr - sr) * t;
        G = sg + (dg - sg) * t;
        Bc = sb + (db - sb) * t;
        // Old-chart ripple bands hugging the coast.
        for (let k = 1; k <= 3; k++) {
          const level = 0.55 + k * 0.62;
          if (Math.abs(dd - level) < rippleW * (1 + k * 0.3)) {
            const al = 0.42 / k;
            R += (rr - R) * al;
            G += (rg - G) * al;
            Bc += (rb - Bc) * al;
          }
        }
        R *= 0.97 + st * 0.06;
        G *= 0.97 + st * 0.06;
        Bc *= 0.97 + st * 0.06;
      }
      const grain = (hash2(pxl, py, seed) - 0.5) * pal.grain;
      px[o] = R + grain;
      px[o + 1] = G + grain;
      px[o + 2] = Bc + grain;
      px[o + 3] = 255;
    }
  }

  // Ink coastline: land pixels within r pixels of the sea.
  const r = ppt >= 18 ? 2 : 1;
  const [kr, kg, kb] = pal.coast;
  for (let py = r; py < CH - r; py++) {
    for (let pxl = r; pxl < CW - r; pxl++) {
      const i = py * CW + pxl;
      if (!isLandPx[i]) continue;
      let near = 0;
      for (let k = 1; k <= r && !near; k++) {
        if (!isLandPx[i - k] || !isLandPx[i + k] || !isLandPx[i - k * CW] || !isLandPx[i + k * CW]) near = k;
      }
      if (!near) continue;
      const al = near === 1 ? 0.9 : 0.35;
      const o = i * 4;
      px[o] += (kr - px[o]) * al;
      px[o + 1] += (kg - px[o + 1]) * al;
      px[o + 2] += (kb - px[o + 2]) * al;
    }
  }
  ctx.putImageData(img, 0, 0);

  // ---- Vector pass (tile units) -------------------------------------------------------------------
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
    ctx.fillStyle = pal.lake;
    ctx.fill();
    ctx.strokeStyle = pal.river;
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
      ctx.lineWidth = (0.8 + (maxW - 0.8) * (k / smooth.length)) * px1;
      ctx.beginPath();
      ctx.moveTo(smooth[k - 1][0], smooth[k - 1][1]);
      ctx.lineTo(smooth[k][0], smooth[k][1]);
      ctx.stroke();
    }
  }

  // Relief and forest glyphs, thinned with a coarse occupancy grid, drawn back-to-front.
  type Glyph = { kind: 'peak' | 'hill' | 'tree'; x: number; y: number; s: number };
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
      const kind = lf?.[y]?.[x];
      if (kind !== 'M') continue;
      const gx = x + 0.5 + (hash2(x, y, seed + 3) - 0.5) * 0.4;
      const gy = y + 0.5 + (hash2(x, y, seed + 4) - 0.5) * 0.3;
      if (fits(gx, gy, 1.15)) place({ kind: 'peak', x: gx, y: gy, s: 0.85 + hash2(x, y, seed + 5) * 0.35 });
    }
  }
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      if (lf?.[y]?.[x] !== 'H') continue;
      const gx = x + 0.5 + (hash2(x, y, seed + 6) - 0.5) * 0.5;
      const gy = y + 0.5;
      if (fits(gx, gy, 1.6)) place({ kind: 'hill', x: gx, y: gy, s: 1 });
    }
  }
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      if (grid.rows[y]?.[x] !== 'F') continue;
      for (let k = 0; k < 2; k++) {
        const gx = x + 0.2 + hash2(x * 3 + k, y, seed + 8) * 0.6;
        const gy = y + 0.25 + hash2(x, y * 3 + k, seed + 9) * 0.6;
        if (fits(gx, gy, 0.85)) place({ kind: 'tree', x: gx, y: gy, s: 0.85 + hash2(x + k, y, seed) * 0.35 });
      }
    }
  }
  glyphs.sort((a, b) => a.y - b.y);
  for (const g of glyphs) {
    if (g.kind === 'peak') {
      const w = 0.55 * g.s;
      const h = 0.8 * g.s;
      const top: [number, number] = [g.x + 0.04, g.y - h * 0.62];
      ctx.beginPath();
      ctx.moveTo(g.x - w, g.y + h * 0.38);
      ctx.lineTo(top[0], top[1]);
      ctx.lineTo(g.x + w, g.y + h * 0.38);
      ctx.closePath();
      ctx.fillStyle = pal.glyphLight;
      ctx.fill();
      ctx.beginPath();
      ctx.moveTo(top[0], top[1]);
      ctx.lineTo(g.x + w, g.y + h * 0.38);
      ctx.lineTo(g.x + w * 0.15, g.y + h * 0.38);
      ctx.closePath();
      ctx.fillStyle = pal.glyphShade;
      ctx.fill();
      ctx.beginPath();
      ctx.moveTo(g.x - w, g.y + h * 0.38);
      ctx.lineTo(top[0], top[1]);
      ctx.lineTo(g.x + w, g.y + h * 0.38);
      ctx.strokeStyle = pal.ink;
      ctx.lineWidth = px1 * 1.2;
      ctx.stroke();
    } else if (g.kind === 'hill') {
      ctx.beginPath();
      ctx.arc(g.x, g.y + 0.3, 0.42, Math.PI * 1.15, Math.PI * 1.85);
      ctx.strokeStyle = pal.inkSoft;
      ctx.lineWidth = px1 * 1.3;
      ctx.stroke();
    } else {
      // Conifer: a small inked triangle on a short trunk.
      const h = 0.5 * g.s;
      const w = 0.2 * g.s;
      ctx.beginPath();
      ctx.moveTo(g.x, g.y - h * 0.6);
      ctx.lineTo(g.x + w, g.y + h * 0.3);
      ctx.lineTo(g.x - w, g.y + h * 0.3);
      ctx.closePath();
      ctx.fillStyle = pal.tree;
      ctx.fill();
      ctx.beginPath();
      ctx.moveTo(g.x, g.y + h * 0.3);
      ctx.lineTo(g.x, g.y + h * 0.5);
      ctx.strokeStyle = pal.tree;
      ctx.lineWidth = px1 * 1.2;
      ctx.stroke();
    }
  }
  ctx.restore();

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

  return { canvas, ppt, landMask };
}

/** Screen-space backdrop under the basemap: deep sea plus a soft vignette. */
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
