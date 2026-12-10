import type { SettlementFrame } from '../data/types';

/** Fallback world size when a dataset carries no dimensions (matches the Python default). */
export const DEFAULT_MAP_SIZE = 60;
/** The Ash Corridor starts at this fraction of the map width (Python: width * 0.57). */
export const CORRIDOR_FRACTION = 0.57;
/** Screen margin kept free around the fitted map for the HUD. */
export const FIT_MARGIN = 28;
export const MIN_ZOOM = 0.75;
export const MAX_ZOOM = 8;

/** Scale maximum zoom smoothly with map dimensions so 240x240 atlases can zoom right into cities. */
export function maxZoomForMap(mapW: number, mapH: number): number {
  return Math.max(MAX_ZOOM, Math.min(28, Math.round(Math.max(mapW, mapH) / 10)));
}

export interface Camera {
  zoom: number;
  panX: number;
  panY: number;
}

/** Map units -> screen pixels: screen = o + unit * scale. One unit = one tile. */
export interface MapTransform {
  scale: number;
  ox: number;
  oy: number;
}

/** Screen area covered by HUD drawers; the map fits into what is left. */
export interface Insets {
  top: number;
  right: number;
  bottom: number;
  left: number;
}

export const NO_INSETS: Insets = { top: 0, right: 0, bottom: 0, left: 0 };

/** The single transform used by drawing and hit-testing alike. */
export function getTransform(
  viewW: number,
  viewH: number,
  mapW: number,
  mapH: number,
  cam: Camera,
  insets: Insets = NO_INSETS,
): MapTransform {
  const areaW = Math.max(120, viewW - insets.left - insets.right);
  const areaH = Math.max(120, viewH - insets.top - insets.bottom);
  const fit = Math.max(0.1, Math.min((areaW - FIT_MARGIN * 2) / mapW, (areaH - FIT_MARGIN * 2) / mapH));
  const scale = fit * cam.zoom;
  return {
    scale,
    ox: insets.left + areaW / 2 - (mapW * scale) / 2 + cam.panX,
    oy: insets.top + areaH / 2 - (mapH * scale) / 2 + cam.panY,
  };
}

/** Entity coordinates are tile indices: draw them at the tile centre. */
export const sx = (t: MapTransform, tileX: number) => t.ox + (tileX + 0.5) * t.scale;
export const sy = (t: MapTransform, tileY: number) => t.oy + (tileY + 0.5) * t.scale;

/** Zoom by `factor` keeping screen point (px, py) fixed; (cx, cy) is the fit-area centre. */
export function zoomAt(
  cam: Camera,
  factor: number,
  px: number,
  py: number,
  cx: number,
  cy: number,
  maxZoom: number = MAX_ZOOM,
): void {
  const next = Math.max(MIN_ZOOM, Math.min(maxZoom, cam.zoom * factor));
  const k = next / cam.zoom;
  cam.panX = px - cx - (px - cx - cam.panX) * k;
  cam.panY = py - cy - (py - cy - cam.panY) * k;
  cam.zoom = next;
}

export type SettlementTier = 'ruin' | 'hamlet' | 'village' | 'town' | 'city' | 'capital';

export function settlementTier(s: SettlementFrame, isCapital: boolean): SettlementTier {
  if (s.status === 'destroyed' || s.urbanTier === 'Ruins') return 'ruin';
  if (isCapital) return 'capital';
  switch (s.urbanTier) {
    case 'City':
      return 'city';
    case 'Town':
      return 'town';
    case 'Hamlet':
      return 'hamlet';
    case 'Village':
      return 'village';
  }
  return s.population >= 3000 ? 'city' : s.population >= 800 ? 'town' : 'village';
}

const TIER_RADIUS: Record<SettlementTier, number> = {
  ruin: 2.6,
  hamlet: 2,
  village: 2.6,
  town: 3.6,
  city: 4.8,
  capital: 5.6,
};

/** Symbol radius in screen pixels; grows gently with zoom. Shared by drawing and hit-testing. */
export function settlementRadius(tier: SettlementTier, t: MapTransform): number {
  return TIER_RADIUS[tier] * Math.max(0.85, Math.min(1.9, Math.sqrt(t.scale / 14)));
}

/** The polity a settlement belongs to: its faction, else its ruling house (older exports, mock world). */
export const realmOf = (s: SettlementFrame): string | null => s.faction || s.house || null;

/** A realm's capital = its most populous active settlement. */
export function capitalIds(settlements: SettlementFrame[]): Set<number> {
  const best = new Map<string, SettlementFrame>();
  for (const s of settlements) {
    const realm = realmOf(s);
    if (s.status !== 'active' || !realm) continue;
    const cur = best.get(realm);
    if (!cur || s.population > cur.population) best.set(realm, s);
  }
  return new Set(Array.from(best.values(), (s) => s.id));
}

/** Deterministic 0..1 hash for jitter and grain. */
export function hash2(x: number, y: number, seed = 0): number {
  let h = Math.imul(x | 0, 374761393) ^ Math.imul(y | 0, 668265263) ^ Math.imul(seed | 0, 2246822519);
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}

/** Smooth value noise in 0..1 at the given frequency (cells per unit). */
export function valueNoise(x: number, y: number, freq: number, seed: number): number {
  const fx = x * freq;
  const fy = y * freq;
  const ix = Math.floor(fx);
  const iy = Math.floor(fy);
  const tx = fx - ix;
  const ty = fy - iy;
  const u = tx * tx * (3 - 2 * tx);
  const v = ty * ty * (3 - 2 * ty);
  const a = hash2(ix, iy, seed);
  const b = hash2(ix + 1, iy, seed);
  const c = hash2(ix, iy + 1, seed);
  const d = hash2(ix + 1, iy + 1, seed);
  return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v;
}

export function pointAlong(pts: Array<[number, number]>, t: number): [number, number] {
  if (pts.length === 1) return pts[0];
  const segs: number[] = [];
  let total = 0;
  for (let i = 1; i < pts.length; i++) {
    const d = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
    segs.push(d);
    total += d;
  }
  let want = Math.max(0, Math.min(1, t)) * total;
  for (let i = 0; i < segs.length; i++) {
    if (want <= segs[i] || i === segs.length - 1) {
      const f = segs[i] > 0 ? Math.min(1, want / segs[i]) : 0;
      return [pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f];
    }
    want -= segs[i];
  }
  return pts[pts.length - 1];
}
