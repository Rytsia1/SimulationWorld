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

/**
 * Each land tile goes to the strongest nearby settlement on the same continent; distance is
 * discounted by sqrt(population) so cities hold wider hinterlands than hamlets.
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
  const contAt = (x: number, y: number) => grid?.continentRows?.[y]?.[x] ?? '1';
  const seatCont = seats.map((s) => contAt(Math.round(s.x), Math.round(s.y)));
  const reach = seats.map((s) => 0.6 + Math.sqrt(s.population) / 40);

  const owner = new Int16Array(W * H).fill(-1);
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      if (grid && (grid.rows[y]?.[x] ?? '~') === '~') continue;
      const c = contAt(x, y);
      let best = 5;
      let who = -1;
      for (let k = 0; k < seats.length; k++) {
        if (grid?.continentRows && seatCont[k] !== c) continue;
        const d = Math.hypot(seats[k].x - x, seats[k].y - y) / reach[k];
        if (d < best) {
          best = d;
          who = seatFaction[k];
        }
      }
      owner[y * W + x] = who;
    }
  }

  // Tile-resolution fill, upscaled with smoothing and clipped to the land mask.
  const tiny = document.createElement('canvas');
  tiny.width = W;
  tiny.height = H;
  const tctx = tiny.getContext('2d')!;
  const colors = names.map((n) => realmColor(n, theme));
  for (let i = 0; i < W * H; i++) {
    if (owner[i] < 0) continue;
    tctx.fillStyle = colors[owner[i]];
    tctx.fillRect(i % W, Math.floor(i / W), 1, 1);
  }
  const fill = document.createElement('canvas');
  fill.width = W * 6;
  fill.height = H * 6;
  const fctx = fill.getContext('2d')!;
  fctx.imageSmoothingEnabled = true;
  fctx.drawImage(tiny, 0, 0, fill.width, fill.height);
  fctx.globalCompositeOperation = 'destination-in';
  fctx.drawImage(landMask, 0, 0, fill.width, fill.height);

  const realms: Realm[] = names.map((name, k) => {
    let cx = 0;
    let cy = 0;
    let n = 0;
    for (let i = 0; i < W * H; i++) {
      if (owner[i] !== k) continue;
      cx += i % W;
      cy += Math.floor(i / W);
      n++;
    }
    return { name, color: colors[k], cx: n ? cx / n : 0, cy: n ? cy / n : 0, tiles: n, segs: borderSegments(owner, W, H, k, grid) };
  });
  return { key, realms, fill };
}

/** Marching squares over a tent-blurred ownership field; segments over open sea are dropped. */
function borderSegments(owner: Int16Array, W: number, H: number, k: number, grid: BiomeGridData | null | undefined): number[] {
  const raw = new Float32Array(W * H);
  for (let i = 0; i < W * H; i++) raw[i] = owner[i] === k ? 1 : 0;
  const f = new Float32Array(W * H);
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      let s = 0;
      let w = 0;
      for (let dy = -1; dy <= 1; dy++) {
        for (let dx = -1; dx <= 1; dx++) {
          const xx = x + dx;
          const yy = y + dy;
          if (xx < 0 || yy < 0 || xx >= W || yy >= H) continue;
          const wt = (dx ? 1 : 2) * (dy ? 1 : 2);
          s += raw[yy * W + xx] * wt;
          w += wt;
        }
      }
      f[y * W + x] = s / w;
    }
  }
  const isSea = (x: number, y: number) =>
    !!grid && (grid.rows[Math.max(0, Math.min(H - 1, Math.round(y)))]?.[Math.max(0, Math.min(W - 1, Math.round(x)))] ?? '~') === '~';
  const segs: number[] = [];
  const lerp = (a: number, b: number) => (0.5 - a) / (b - a);
  for (let y = 0; y < H - 1; y++) {
    for (let x = 0; x < W - 1; x++) {
      const tl = f[y * W + x];
      const tr = f[y * W + x + 1];
      const br = f[(y + 1) * W + x + 1];
      const bl = f[(y + 1) * W + x];
      const pts: Array<[number, number]> = [];
      if ((tl - 0.5) * (tr - 0.5) < 0) pts.push([x + lerp(tl, tr), y]);
      if ((tr - 0.5) * (br - 0.5) < 0) pts.push([x + 1, y + lerp(tr, br)]);
      if ((bl - 0.5) * (br - 0.5) < 0) pts.push([x + lerp(bl, br), y + 1]);
      if ((tl - 0.5) * (bl - 0.5) < 0) pts.push([x, y + lerp(tl, bl)]);
      for (let p = 0; p + 1 < pts.length; p += 2) {
        const [x1, y1] = pts[p];
        const [x2, y2] = pts[p + 1];
        if (isSea((x1 + x2) / 2, (y1 + y2) / 2)) continue;
        segs.push(x1, y1, x2, y2);
      }
    }
  }
  return segs;
}
