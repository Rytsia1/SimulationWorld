import type { BiomeGridData, SettlementFrame, ThemeMode } from '../data/types';
import { realmOf } from './geometry';
import { realmColor } from './theme';

export interface Realm {
  name: string;
  color: string;
  /** Centroid of owned tiles, in tile-index space. */
  cx: number;
  cy: number;
  tiles: number;
  /** Border segments x1,y1,x2,y2 in tile-index space. */
  segs: number[];
}

export interface Territory {
  key: string;
  realms: Realm[];
  /** Realm fill at 6 px/tile clipped to land, aligned with the map rectangle. */
  fill: HTMLCanvasElement;
}

/** Inexpensive identity for "could ownership have changed?". */
export function territoryKey(settlements: SettlementFrame[], theme: ThemeMode): string {
  let k = theme;
  for (const s of settlements) {
    if (s.status === 'active' && realmOf(s)) k += `|${s.id}:${realmOf(s)}:${Math.round(Math.sqrt(s.population))}`;
  }
  return k;
}

function parseHexRgb(hex: string): [number, number, number] {
  const clean = hex.replace('#', '');
  if (clean.length === 3) {
    return [
      parseInt(clean[0] + clean[0], 16) || 0,
      parseInt(clean[1] + clean[1], 16) || 0,
      parseInt(clean[2] + clean[2], 16) || 0,
    ];
  }
  return [
    parseInt(clean.slice(0, 2), 16) || 0,
    parseInt(clean.slice(2, 4), 16) || 0,
    parseInt(clean.slice(4, 6), 16) || 0,
  ];
}

/**
 * Each land tile goes to the strongest nearby settlement on the same continent; distance is
 * discounted by sqrt(population) so cities hold wider hinterlands than hamlets.
 * Runs at full tile resolution (including 240x240) using per-seat bounding boxes and ImageData writes.
 */
export function computeTerritory(
  grid: BiomeGridData | null | undefined,
  W: number,
  H: number,
  settlements: SettlementFrame[],
  landMask: HTMLCanvasElement,
  theme: ThemeMode,
): Territory {
  const key = territoryKey(settlements, theme);
  const names: string[] = [];
  const index = new Map<string, number>();
  const seats = settlements.filter((s) => s.status === 'active' && realmOf(s));
  const seatFaction = seats.map((s) => {
    const realm = realmOf(s)!;
    let i = index.get(realm);
    if (i === undefined) {
      i = names.length;
      index.set(realm, i);
      names.push(realm);
    }
    return i;
  });
  const mapScale = Math.max(1, ((W + H) * 0.5) / 60);
  const contAt = (x: number, y: number) => grid?.continentRows?.[y]?.[x] ?? '1';
  const seatCont = seats.map((s) => contAt(Math.round(s.x), Math.round(s.y)));
  const reach = seats.map((s) => (0.6 + Math.sqrt(s.population) / 40) * mapScale);

  const N = W * H;
  const landFlags = new Uint8Array(N);
  for (let y = 0; y < H; y++) {
    const row = grid?.rows[y];
    const rowOff = y * W;
    for (let x = 0; x < W; x++) {
      if (!grid || (row?.[x] ?? '~') !== '~') landFlags[rowOff + x] = 1;
    }
  }

  const owner = new Int16Array(N).fill(-1);
  const bestSq = new Float32Array(N).fill(25.0); // normalized (dist / reach)^2 < 5^2

  for (let k = 0; k < seats.length; k++) {
    const r = reach[k];
    const maxRadius = 5.0 * r;
    const invR2 = 1.0 / (r * r);
    const sx0 = seats[k].x;
    const sy0 = seats[k].y;
    const x0 = Math.max(0, Math.floor(sx0 - maxRadius));
    const x1 = Math.min(W - 1, Math.ceil(sx0 + maxRadius));
    const y0 = Math.max(0, Math.floor(sy0 - maxRadius));
    const y1 = Math.min(H - 1, Math.ceil(sy0 + maxRadius));
    const sc = seatCont[k];
    const fac = seatFaction[k];
    const checkCont = Boolean(grid?.continentRows);

    for (let y = y0; y <= y1; y++) {
      const dy = sy0 - y;
      const dy2 = dy * dy;
      const rowOff = y * W;
      const cRow = checkCont ? grid!.continentRows![y] : undefined;
      for (let x = x0; x <= x1; x++) {
        const idx = rowOff + x;
        if (!landFlags[idx]) continue;
        if (cRow && (cRow[x] ?? '1') !== sc) continue;
        const dx = sx0 - x;
        const normSq = (dx * dx + dy2) * invR2;
        if (normSq < bestSq[idx]) {
          bestSq[idx] = normSq;
          owner[idx] = fac;
        }
      }
    }
  }

  // Direct ImageData write for full-tile fill, upscaled smoothly and clipped to the high-res land mask.
  const tiny = document.createElement('canvas');
  tiny.width = W;
  tiny.height = H;
  const tctx = tiny.getContext('2d')!;
  const colors = names.map((n) => realmColor(n, theme));
  const rgbs = colors.map(parseHexRgb);
  const img = tctx.createImageData(W, H);
  const data = img.data;
  const realmCount = names.length;
  const sumX = new Float64Array(realmCount);
  const sumY = new Float64Array(realmCount);
  const counts = new Int32Array(realmCount);
  const minX = new Int32Array(realmCount).fill(W);
  const minY = new Int32Array(realmCount).fill(H);
  const maxX = new Int32Array(realmCount).fill(-1);
  const maxY = new Int32Array(realmCount).fill(-1);

  for (let y = 0; y < H; y++) {
    const rowOff = y * W;
    for (let x = 0; x < W; x++) {
      const i = rowOff + x;
      const who = owner[i];
      if (who < 0) continue;
      const p = i * 4;
      const rgb = rgbs[who];
      data[p] = rgb[0];
      data[p + 1] = rgb[1];
      data[p + 2] = rgb[2];
      data[p + 3] = 255;
      sumX[who] += x;
      sumY[who] += y;
      counts[who] += 1;
      if (x < minX[who]) minX[who] = x;
      if (x > maxX[who]) maxX[who] = x;
      if (y < minY[who]) minY[who] = y;
      if (y > maxY[who]) maxY[who] = y;
    }
  }
  tctx.putImageData(img, 0, 0);

  const fillScale = N > 25000 ? 4 : 6;
  const fill = document.createElement('canvas');
  fill.width = W * fillScale;
  fill.height = H * fillScale;
  const fctx = fill.getContext('2d')!;
  fctx.imageSmoothingEnabled = true;
  fctx.drawImage(tiny, 0, 0, fill.width, fill.height);
  fctx.globalCompositeOperation = 'destination-in';
  fctx.drawImage(landMask, 0, 0, fill.width, fill.height);

  const realms: Realm[] = names.map((name, k) => {
    const n = counts[k];
    return {
      name,
      color: colors[k],
      cx: n ? sumX[k] / n : 0,
      cy: n ? sumY[k] / n : 0,
      tiles: n,
      segs: n ? borderSegments(owner, W, H, k, grid, minX[k], minY[k], maxX[k], maxY[k]) : [],
    };
  });
  return { key, realms, fill };
}

/** Marching squares over a tent-blurred ownership field within the realm's bounding box; sea segments dropped. */
function borderSegments(
  owner: Int16Array,
  W: number,
  H: number,
  k: number,
  grid: BiomeGridData | null | undefined,
  bx0: number,
  by0: number,
  bx1: number,
  by1: number,
): number[] {
  const x0 = Math.max(0, bx0 - 2);
  const y0 = Math.max(0, by0 - 2);
  const x1 = Math.min(W - 1, bx1 + 2);
  const y1 = Math.min(H - 1, by1 + 2);
  const bw = x1 - x0 + 1;
  const bh = y1 - y0 + 1;
  if (bw < 2 || bh < 2) return [];

  const f = new Float32Array(bw * bh);
  for (let ly = 0; ly < bh; ly++) {
    const y = y0 + ly;
    for (let lx = 0; lx < bw; lx++) {
      const x = x0 + lx;
      let s = 0;
      let w = 0;
      for (let dy = -1; dy <= 1; dy++) {
        const yy = y + dy;
        if (yy < 0 || yy >= H) continue;
        const rowOff = yy * W;
        for (let dx = -1; dx <= 1; dx++) {
          const xx = x + dx;
          if (xx < 0 || xx >= W) continue;
          const wt = (dx ? 1 : 2) * (dy ? 1 : 2);
          if (owner[rowOff + xx] === k) s += wt;
          w += wt;
        }
      }
      f[ly * bw + lx] = s / w;
    }
  }
  const isSea = (x: number, y: number) =>
    !!grid && (grid.rows[Math.max(0, Math.min(H - 1, Math.round(y)))]?.[Math.max(0, Math.min(W - 1, Math.round(x)))] ?? '~') === '~';
  const segs: number[] = [];
  const lerp = (a: number, b: number) => (0.5 - a) / (b - a);
  for (let ly = 0; ly < bh - 1; ly++) {
    const y = y0 + ly;
    for (let lx = 0; lx < bw - 1; lx++) {
      const x = x0 + lx;
      const tl = f[ly * bw + lx];
      const tr = f[ly * bw + lx + 1];
      const br = f[(ly + 1) * bw + lx + 1];
      const bl = f[(ly + 1) * bw + lx];
      const pts: Array<[number, number]> = [];
      if ((tl - 0.5) * (tr - 0.5) < 0) pts.push([x + lerp(tl, tr), y]);
      if ((tr - 0.5) * (br - 0.5) < 0) pts.push([x + 1, y + lerp(tr, br)]);
      if ((bl - 0.5) * (br - 0.5) < 0) pts.push([x + lerp(bl, br), y + 1]);
      if ((tl - 0.5) * (bl - 0.5) < 0) pts.push([x, y + lerp(tl, bl)]);
      for (let p = 0; p + 1 < pts.length; p += 2) {
        const [x1s, y1s] = pts[p];
        const [x2s, y2s] = pts[p + 1];
        if (isSea((x1s + x2s) / 2, (y1s + y2s) / 2)) continue;
        segs.push(x1s, y1s, x2s, y2s);
      }
    }
  }
  return segs;
}
