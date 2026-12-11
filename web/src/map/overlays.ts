import { aliveIn } from '../data/dnd';
import type { NotableInfo, SettlementFrame, SnapshotFrame, ThemeMode, WorldMetadata } from '../data/types';
import { capitalIds, hash2, pointAlong, realmOf, settlementRadius, settlementTier, sx, sy, type MapTransform, type SettlementTier } from './geometry';
import type { LabelReq, Rect } from './labels';
import { spaced } from './labels';
import { drawPixelSprite, spriteFrames, spriteGrid, spritePx, type SpriteId } from './pixelSprites';
import { ATLAS_FONT, UI_FONT, realmColor, type AtlasPalette } from './theme';

export type MapMode = 'terrain' | 'political' | 'trade' | 'diplomacy';

export interface MapLayers {
  arcane: boolean;
  dungeons: boolean;
  institutions: boolean;
  adventurers: boolean;
  lanes: boolean;
  ships: boolean;
  migrations: boolean;
  notables: boolean;
  /** Ambient world effects: clouds, dragons, battle fires, volcano smoke, coast glints. */
  atmosphere: boolean;
}

export const DEFAULT_LAYERS: MapLayers = {
  atmosphere: true,
  arcane: true,
  dungeons: true,
  institutions: true,
  adventurers: false,
  lanes: true,
  ships: true,
  migrations: true,
  notables: true,
};

export interface PulseRing {
  key: string;
  x: number;
  y: number;
  color: string;
  label: string;
  impact: number;
  bornAt: number;
}

export interface Scene {
  ctx: CanvasRenderingContext2D;
  t: MapTransform;
  pal: AtlasPalette;
  theme: ThemeMode;
  frame: SnapshotFrame;
  meta: WorldMetadata;
  year: number;
  now: number;
  reducedMotion: boolean;
  selId: number | null;
  hoverId: number | null;
  selHouse: string | null;
  mode: MapMode;
  layers: MapLayers;
  labels: LabelReq[];
  obstacles: Rect[];
  ambient?: Ambient;
}

/** Inputs for the ambient effects layer. Positions are in map units: screen = t.ox + x * t.scale. */
export interface Ambient {
  /** Basemap art pixels per tile; effects are drawn on the same art-pixel grid as the terrain. */
  ppt: number;
  width: number;
  height: number;
  pad: number;
  seed: number;
  volcanoes: Array<[number, number]>;
  coast: Array<[number, number]>;
  /** Recent battles, sacks and dragon burns (tile coordinates) with their age in years. */
  fires: Array<{ x: number; y: number; age: number }>;
}

const isDark = (s: Scene) => s.theme === 'dark';
const wave = (s: Scene, speed: number, phase: number, amp: number) =>
  s.reducedMotion ? 1 : 1 - amp + amp * Math.sin(s.now * speed + phase);

// ---- Pixel sprites ---------------------------------------------------------------------------------

/** Same gentle zoom growth as settlement symbols. */
const zoomK = (t: MapTransform) => Math.max(0.85, Math.min(1.9, Math.sqrt(t.scale / 14)));
const screenDpr = () => Math.min(window.devicePixelRatio || 1, 2);
/** Light rim around sprite outlines on the night map, where the dark outline alone disappears. */
const nightHalo = (s: Scene) => (isDark(s) ? 'rgba(236, 224, 196, 0.45)' : null);
/** Two-frame sprites alternate about twice a second, de-synced per entity. */
const frameOf = (s: Scene, id: SpriteId, phase: number) => (s.reducedMotion ? 0 : Math.floor(s.now / 450 + phase) % spriteFrames(id));
const NEUTRAL_BANNER = '#9a948a';

/** Sprite size for a small map marker of `base` CSS px at zoom 14 (0 when too small to stay crisp). */
const markerPx = (id: SpriteId, base: number, t: MapTransform) => spritePx(spriteGrid(id), base * zoomK(t), screenDpr());

function settlementSpriteId(st: SettlementFrame, tier: SettlementTier): SpriteId {
  if (tier === 'ruin') return 'ruin';
  if (tier === 'capital') return 'capital';
  if (tier !== 'city') return tier;
  if (st.isLichRuled) return 'city_lich';
  const race = (st.race ?? '').toLowerCase();
  if (race.includes('elf')) return 'city_elf';
  if (race.includes('dwarf')) return 'city_dwarf';
  if (race.includes('dragonborn')) return 'city_dragonborn';
  if (race.includes('orc')) return 'city_orc';
  return 'city_human';
}

/** Screen size of a settlement sprite; 0 means it is too small to stay crisp and the plain symbol is drawn. */
export function settlementSpritePx(tier: SettlementTier, t: MapTransform): number {
  const grid = tier === 'city' || tier === 'capital' ? 24 : 16;
  return spritePx(grid, settlementRadius(tier, t) * 3.2, screenDpr());
}

/** Radius of a settlement's visible mark (sprite or symbol): rings, badges, labels and hit-testing use it. */
export function settlementMarkRadius(tier: SettlementTier, t: MapTransform): number {
  return Math.max(settlementRadius(tier, t), settlementSpritePx(tier, t) * 0.42);
}

function cross(ctx: CanvasRenderingContext2D, x: number, y: number, r: number) {
  ctx.beginPath();
  ctx.moveTo(x - r, y - r);
  ctx.lineTo(x + r, y + r);
  ctx.moveTo(x + r, y - r);
  ctx.lineTo(x - r, y + r);
  ctx.stroke();
}

// ---- Arcane: rifts, ley lines, dead / wild magic zones ---------------------------------------------

export function drawInstitutionsAndRuins(s: Scene): void {
  const { ctx, t } = s;
  const dark = isDark(s);
  const ruins = s.meta.ancientSettlements ?? [];
  const insts = s.meta.institutions ?? [];

  ctx.save();
  // 1. Pre-timeline Ancient Ruins (golden-rune monolith sprites; diamonds when zoomed far out)
  const ruinPx = markerPx('ancient_ruin', 13, t);
  for (const r of ruins) {
    const px = sx(t, r.x);
    const py = sy(t, r.y);
    if (ruinPx > 0) {
      drawPixelSprite(ctx, 'ancient_ruin', px, py, ruinPx, { frame: frameOf(s, 'ancient_ruin', r.x * 0.31 + r.y * 0.17), halo: nightHalo(s) });
      continue;
    }
    const rad = Math.max(3.5, Math.min(6, t.scale * 0.42));
    ctx.beginPath();
    ctx.moveTo(px, py - rad);
    ctx.lineTo(px + rad, py);
    ctx.lineTo(px, py + rad);
    ctx.lineTo(px - rad, py);
    ctx.closePath();
    ctx.fillStyle = dark ? 'rgba(250, 204, 21, 0.78)' : 'rgba(161, 98, 7, 0.78)';
    ctx.fill();
    ctx.strokeStyle = dark ? 'rgba(15, 23, 42, 0.85)' : 'rgba(255, 251, 235, 0.9)';
    ctx.lineWidth = 1;
    ctx.stroke();
  }

  // 2. Major active Arcane & Religious Institution halos on host settlements
  if (insts.length > 0) {
    const byCity = new Map<number, { arcane: number; religious: number }>();
    for (const inst of insts) {
      if (!inst.active || !inst.settlementId) continue;
      if (inst.kind !== 'arcane' && inst.kind !== 'religious') continue;
      const cur = byCity.get(inst.settlementId) ?? { arcane: 0, religious: 0 };
      if (inst.kind === 'arcane') cur.arcane += 1;
      else cur.religious += 1;
      byCity.set(inst.settlementId, cur);
    }
    const caps = capitalIds(s.frame.settlements);
    for (const st of s.frame.settlements) {
      if (st.status !== 'active') continue;
      const counts = byCity.get(st.id);
      if (!counts) continue;
      const px = sx(t, st.x);
      const py = sy(t, st.y);
      const baseR = settlementMarkRadius(settlementTier(st, caps.has(st.id)), t) + 4.5;
      if (counts.arcane > 0) {
        ctx.beginPath();
        ctx.arc(px, py, baseR, -Math.PI * 0.85, Math.PI * 0.15);
        ctx.strokeStyle = dark ? 'rgba(167, 139, 250, 0.85)' : 'rgba(109, 40, 217, 0.75)';
        ctx.lineWidth = 1.6;
        ctx.stroke();
      }
      if (counts.religious > 0) {
        ctx.beginPath();
        ctx.arc(px, py, baseR + 2.2, Math.PI * 0.15, Math.PI * 1.15);
        ctx.strokeStyle = dark ? 'rgba(251, 191, 36, 0.75)' : 'rgba(180, 83, 9, 0.65)';
        ctx.lineWidth = 1.4;
        ctx.stroke();
      }
    }
  }
  ctx.restore();
}

/**
 * Arcane sprites that sit on a settlement in the data (magic zones and descended hosts are centred on cities), so
 * they are drawn after the settlements, hovering just above them instead of hidden underneath.
 */
export function drawArcaneSky(s: Scene): void {
  const { ctx, t, year } = s;
  const dark = isDark(s);
  ctx.save();
  const hover = (sprite: SpriteId, x: number, y: number, id: number, base: number) => {
    const px = markerPx(sprite, base, t);
    if (px <= 0) return 0;
    drawPixelSprite(ctx, sprite, sx(t, x), sy(t, y) - px * 0.95, px, { frame: frameOf(s, sprite, id * 0.43), halo: nightHalo(s) });
    return px;
  };
  for (const z of s.meta.deadMagicZones ?? []) if (year >= z.createdYear && year < z.expiresYear) hover('vortex_dead', z.x, z.y, z.id, 14);
  for (const z of s.meta.wildMagicZones ?? []) if (year >= z.createdYear && year < z.expiresYear) hover('vortex_wild', z.x, z.y, z.id, 14);
  for (const h of s.meta.celestialHosts ?? []) {
    if (year < h.descendedYear || year > h.expiresYear) continue;
    const px = hover('celestial_host', h.x, h.y, h.id, 16);
    s.labels.push({ text: h.lordName ?? 'Celestial Host', x: sx(t, h.x), y: sy(t, h.y) - px * 0.95, font: `italic 600 10px ${ATLAS_FONT}`, color: dark ? '#fde68a' : '#92400e', halo: s.pal.halo, priority: 50, offset: Math.max(8, px * 0.5) });
  }
  ctx.restore();
}

export function drawArcane(s: Scene): void {
  const { ctx, t, year } = s;
  const dark = isDark(s);
  ctx.save();
  ctx.lineCap = 'round';
  ctx.strokeStyle = dark ? 'rgba(169, 139, 240, 0.28)' : 'rgba(91, 63, 160, 0.22)';
  ctx.lineWidth = 1.3;
  ctx.setLineDash([2, 5]);
  for (const ll of s.meta.leyLines ?? []) {
    if (!ll.points || ll.points.length < 2) continue;
    ctx.beginPath();
    ll.points.forEach(([x, y], i) => (i ? ctx.lineTo(sx(t, x), sy(t, y)) : ctx.moveTo(sx(t, x), sy(t, y))));
    ctx.stroke();
  }
  ctx.setLineDash([]);
  ctx.fillStyle = dark ? 'rgba(190, 170, 250, 0.8)' : 'rgba(91, 63, 160, 0.7)';
  for (const nx of s.meta.leyNexuses ?? []) {
    ctx.beginPath();
    ctx.arc(sx(t, nx.x), sy(t, nx.y), 2.4 * wave(s, 0.003, nx.x, 0.15), 0, Math.PI * 2);
    ctx.fill();
  }

  const zone = (x: number, y: number, radius: number, id: number, inner: string, ring: string, dash: number[], label: string) => {
    const cx = sx(t, x);
    const cy = sy(t, y);
    const rad = Math.max(8, radius * t.scale) * wave(s, 0.004, id, 0.06);
    const g = ctx.createRadialGradient(cx, cy, 2, cx, cy, rad);
    g.addColorStop(0, inner);
    g.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(cx, cy, rad, 0, Math.PI * 2);
    ctx.fill();
    // Thin, faint rim: zones are context, not the main subject of the map.
    ctx.setLineDash(dash);
    ctx.strokeStyle = ring;
    ctx.globalAlpha = 0.45;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(cx, cy, rad, 0, Math.PI * 2);
    ctx.stroke();
    ctx.globalAlpha = 1;
    ctx.setLineDash([]);
    s.labels.push({ text: label, x: cx, y: cy - rad - 7, font: `italic 600 10px ${ATLAS_FONT}`, color: ring, halo: s.pal.halo, priority: 45, offset: 0 });
  };
  for (const z of s.meta.deadMagicZones ?? []) {
    if (year < z.createdYear || year >= z.expiresYear) continue;
    zone(z.x, z.y, z.radius, z.id, dark ? 'rgba(56,189,248,0.22)' : 'rgba(14,116,144,0.18)', dark ? '#7dd3fc' : '#0e7490', [5, 4], 'Dead Magic');
  }
  for (const z of s.meta.wildMagicZones ?? []) {
    if (year < z.createdYear || year >= z.expiresYear) continue;
    zone(z.x, z.y, z.radius, z.id, dark ? 'rgba(217,70,239,0.22)' : 'rgba(162,28,175,0.16)', dark ? '#e879f9' : '#7e22ce', [3, 3, 7, 3], 'Wild Magic');
  }
  for (const rift of s.meta.rifts ?? []) {
    if (year < rift.openedYear || (rift.closedYear !== null && year >= rift.closedYear)) continue;
    const cx = sx(t, rift.x);
    const cy = sy(t, rift.y);
    const p = wave(s, 0.006, rift.id, 0.12);
    const aura = Math.max(14, 2.4 * t.scale) * p;
    const g = ctx.createRadialGradient(cx, cy, 1, cx, cy, aura);
    g.addColorStop(0, 'rgba(192, 38, 211, 0.5)');
    g.addColorStop(0.6, 'rgba(153, 27, 27, 0.2)');
    g.addColorStop(1, 'rgba(153, 27, 27, 0)');
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(cx, cy, aura, 0, Math.PI * 2);
    ctx.fill();
    const riftPx = markerPx('rift', 14, t);
    if (riftPx > 0) {
      drawPixelSprite(ctx, 'rift', cx, cy, riftPx, { frame: frameOf(s, 'rift', rift.id * 0.53), halo: nightHalo(s) });
    } else {
      ctx.strokeStyle = dark ? '#e879f9' : '#86198f';
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.arc(cx, cy, 5 * p, 0, Math.PI * 2);
      ctx.stroke();
    }
    s.labels.push({ text: 'Abyssal Rift', x: cx, y: cy, font: `italic 600 10px ${ATLAS_FONT}`, color: dark ? '#f5d0fe' : '#701a75', halo: s.pal.halo, priority: 50, offset: 6 });
  }
  // Descended celestial hosts: a pulsing golden aura on the ground (the host itself hovers in drawArcaneSky).
  for (const h of s.meta.celestialHosts ?? []) {
    if (year < h.descendedYear || year > h.expiresYear) continue;
    const hx = sx(t, h.x);
    const hy = sy(t, h.y);
    const p = wave(s, 0.004, h.id * 0.7, 0.12);
    const aura = Math.max(16, 2.2 * t.scale) * p;
    const g = ctx.createRadialGradient(hx, hy, 1, hx, hy, aura);
    g.addColorStop(0, dark ? 'rgba(253, 224, 71, 0.45)' : 'rgba(234, 179, 8, 0.38)');
    g.addColorStop(1, 'rgba(253, 224, 71, 0)');
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(hx, hy, aura, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

// ---- Trade & sea -----------------------------------------------------------------------------------

/** Route an overseas trade line through the sea lane linking its two continents. */
function overseasPath(s: Scene, x1: number, y1: number, x2: number, y2: number): Array<[number, number]> | null {
  const grid = s.meta.biomeGrid;
  if (!grid?.continentRows || !grid.seaLanes?.length) return null;
  const cont = (x: number, y: number) => parseInt(grid.continentRows![Math.round(y)]?.[Math.round(x)] ?? '0', 36);
  const a = cont(x1, y1);
  const b = cont(x2, y2);
  const lane = grid.seaLanes.find((l) => (l.a === a && l.b === b) || (l.a === b && l.b === a));
  if (!lane) return null;
  let path: Array<[number, number]> = [lane.portA, ...lane.waypoints, lane.portB];
  if (lane.a !== a) path = path.reverse();
  return [[x1, y1], ...path, [x2, y2]];
}

export function drawTrade(s: Scene): void {
  const { ctx, t, pal } = s;
  ctx.save();
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  for (const tr of s.frame.activeTradeRoutes ?? []) {
    const disrupted = tr.status === 'DISRUPTED';
    const focused = s.selId !== null && (tr.exporterId === s.selId || tr.importerId === s.selId);
    const color = disrupted ? (tr.smuggled ? pal.smuggled : pal.danger) : tr.mode === 'SEA' ? pal.sea : pal.trade;
    ctx.strokeStyle = color;
    ctx.globalAlpha = focused ? 0.95 : disrupted ? 0.75 : 0.6;
    ctx.lineWidth = (focused ? 2.4 : 1.4) + Math.min(1.2, tr.dependency * 0.8);
    ctx.setLineDash(disrupted ? [4, 4] : tr.mode === 'SEA' ? [7, 4] : []);
    const lane = tr.overseas ? overseasPath(s, tr.x1, tr.y1, tr.x2, tr.y2) : null;
    let mx: number;
    let my: number;
    ctx.beginPath();
    if (lane) {
      lane.forEach(([x, y], i) => (i ? ctx.lineTo(sx(t, x), sy(t, y)) : ctx.moveTo(sx(t, x), sy(t, y))));
      [mx, my] = pointAlong(lane, 0.5).map((v, i) => (i ? sy(t, v) : sx(t, v))) as [number, number];
    } else {
      const ax = sx(t, tr.x1);
      const ay = sy(t, tr.y1);
      const bx = sx(t, tr.x2);
      const by = sy(t, tr.y2);
      const lift = Math.min(16, Math.hypot(bx - ax, by - ay) * 0.12);
      const cx = (ax + bx) / 2;
      const cy = (ay + by) / 2 - lift;
      ctx.moveTo(ax, ay);
      ctx.quadraticCurveTo(cx, cy, bx, by);
      mx = 0.25 * ax + 0.5 * cx + 0.25 * bx;
      my = 0.25 * ay + 0.5 * cy + 0.25 * by;
    }
    ctx.stroke();
    ctx.setLineDash([]);
    if (disrupted) {
      ctx.lineWidth = 1.6;
      cross(ctx, mx, my, 3.5);
    }
  }
  ctx.restore();
}

export function drawSeaLanes(s: Scene): void {
  const { ctx, t, pal } = s;
  ctx.save();
  ctx.setLineDash([2, 6]);
  ctx.lineCap = 'round';
  ctx.lineWidth = 1.2;
  ctx.strokeStyle = pal.sea;
  ctx.globalAlpha = 0.55;
  for (const ln of s.meta.biomeGrid?.seaLanes ?? []) {
    const pts: Array<[number, number]> = [ln.portA, ...ln.waypoints, ln.portB];
    ctx.beginPath();
    pts.forEach(([x, y], i) => (i ? ctx.lineTo(sx(t, x), sy(t, y)) : ctx.moveTo(sx(t, x), sy(t, y))));
    ctx.stroke();
  }
  ctx.restore();
}

const JOURNEY_COLOR: Record<string, string> = { ENVOY: '#e6b832', COLONISTS: '#3fae68', MIGRANTS: '#e07a34', EXPLORERS: '#2f9fc4' };

export function drawJourneys(s: Scene, envoysOnly: boolean): void {
  const { ctx, t } = s;
  ctx.save();
  ctx.lineWidth = 1.2;
  ctx.strokeStyle = s.pal.halo;
  for (const jn of s.frame.activeJourneys ?? []) {
    if (envoysOnly && jn.kind !== 'ENVOY') continue;
    const prog = (s.year - jn.departYear) / Math.max(1, jn.arriveYear - jn.departYear);
    if (prog < 0 || prog > 1.02 || jn.waypoints.length < 2) continue;
    const [wx, wy] = pointAlong(jn.waypoints, prog);
    const gx = sx(t, wx);
    const gy = sy(t, wy);
    const id: SpriteId = jn.kind === 'ENVOY' ? 'caravan' : jn.kind === 'COLONISTS' ? 'ship_war' : 'ship';
    const jPx = markerPx(id, 13, t);
    if (jPx > 0) {
      // Face the way it travels: sprites are drawn heading right.
      const [ax] = pointAlong(jn.waypoints, Math.max(0, Math.min(1, prog) - 0.02));
      const [bx] = pointAlong(jn.waypoints, Math.min(1, Math.max(0, prog) + 0.02));
      drawPixelSprite(ctx, id, gx, gy, jPx, {
        frame: frameOf(s, id, jn.departYear * 0.29),
        banner: JOURNEY_COLOR[jn.kind] ?? '#2f9fc4',
        halo: nightHalo(s),
        flip: bx < ax,
      });
      continue;
    }
    ctx.fillStyle = JOURNEY_COLOR[jn.kind] ?? '#2f9fc4';
    ctx.beginPath();
    if (jn.kind === 'ENVOY') {
      ctx.moveTo(gx, gy - 5);
      ctx.lineTo(gx + 4, gy);
      ctx.lineTo(gx, gy + 5);
      ctx.lineTo(gx - 4, gy);
      ctx.closePath();
    } else {
      // Hull + sail.
      ctx.moveTo(gx - 5, gy + 2);
      ctx.lineTo(gx + 5, gy + 2);
      ctx.lineTo(gx + 2, gy + 5);
      ctx.lineTo(gx - 2, gy + 5);
      ctx.closePath();
      ctx.moveTo(gx, gy - 6);
      ctx.lineTo(gx + 4, gy + 1);
      ctx.lineTo(gx, gy + 1);
      ctx.closePath();
    }
    ctx.fill();
    ctx.stroke();
  }
  ctx.restore();
}

export function drawMigrations(s: Scene): void {
  const { ctx, t, pal } = s;
  const dark = isDark(s);
  ctx.save();
  for (const mw of s.frame.activeMigrations ?? []) {
    const alpha = Math.max(0.22, 1 - Math.max(0, s.year - mw.year) / 34);
    const x1 = sx(t, mw.x1);
    const y1 = sy(t, mw.y1);
    const x2 = sx(t, mw.x2);
    const y2 = sy(t, mw.y2);
    const len = Math.hypot(x2 - x1, y2 - y1);
    if (len < 4) continue;
    // Lift the arc off the straight line so it never hides trade routes.
    const lift = Math.min(28, 12 + len * 0.14);
    const mx = (x1 + x2) / 2 - ((y2 - y1) / len) * lift;
    const my = (y1 + y2) / 2 + ((x2 - x1) / len) * lift;
    const color = !mw.accepted
      ? pal.inkSoft
      : mw.cause === 'ECONOMIC'
        ? dark ? '#34d399' : '#05875f'
        : mw.cause === 'DISCRIMINATION'
          ? dark ? '#e879f9' : '#a21caf'
          : pal.migration;
    ctx.globalAlpha = alpha * 0.85;
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.lineWidth = mw.count >= 250 ? 2 : 1.4;
    ctx.setLineDash(!mw.accepted ? [3, 4] : mw.cause === 'ECONOMIC' ? [5, 3] : []);
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.quadraticCurveTo(mx, my, x2, y2);
    ctx.stroke();
    ctx.setLineDash([]);
    const k = 0.88;
    const ax = (1 - k) ** 2 * x1 + 2 * (1 - k) * k * mx + k * k * x2;
    const ay = (1 - k) ** 2 * y1 + 2 * (1 - k) * k * my + k * k * y2;
    const ang = Math.atan2(2 * (1 - k) * (my - y1) + 2 * k * (y2 - my), 2 * (1 - k) * (mx - x1) + 2 * k * (x2 - mx));
    ctx.beginPath();
    ctx.moveTo(ax, ay);
    ctx.lineTo(ax - 5.5 * Math.cos(ang - 0.48), ay - 5.5 * Math.sin(ang - 0.48));
    ctx.lineTo(ax - 5.5 * Math.cos(ang + 0.48), ay - 5.5 * Math.sin(ang + 0.48));
    ctx.closePath();
    ctx.fill();
    if (mw.culturalExchange) {
      ctx.fillStyle = pal.pact;
      ctx.beginPath();
      ctx.arc(0.25 * x1 + 0.5 * mx + 0.25 * x2, 0.25 * y1 + 0.5 * my + 0.25 * y2, 2.6, 0, Math.PI * 2);
      ctx.fill();
    }
  }
  ctx.restore();
}

// ---- Diplomacy -------------------------------------------------------------------------------------

export function drawDiplomacy(s: Scene): void {
  const { ctx, t, pal } = s;
  ctx.save();
  ctx.lineCap = 'round';
  for (const rel of s.frame.factionRelations ?? []) {
    const x1 = sx(t, rel.x1);
    const y1 = sy(t, rel.y1);
    const x2 = sx(t, rel.x2);
    const y2 = sy(t, rel.y2);
    let color = pal.inkSoft;
    let dash = [1, 4];
    let width = 1;
    if (rel.status === 'AT_WAR') [color, dash, width] = [pal.war, [], 2.2];
    else if (rel.status === 'ALLIED') [color, dash, width] = [pal.ally, [], 2];
    else if (rel.tradePact) [color, dash, width] = [pal.pact, [6, 3], 1.6];
    else if (rel.embassy) [color, dash, width] = [pal.embassy, [1, 3], 1.6];
    ctx.setLineDash(dash);
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.stroke();
    if (rel.embargo) {
      ctx.setLineDash([]);
      ctx.strokeStyle = pal.war;
      ctx.lineWidth = 1.8;
      cross(ctx, (x1 + x2) / 2, (y1 + y2) / 2, 4);
    }
  }
  ctx.restore();
}

// ---- Dungeons, lineage, quests, parties -----------------------------------------------------------

export function drawDungeons(s: Scene): void {
  const { ctx, t } = s;
  const dark = isDark(s);
  ctx.save();
  for (const d of s.frame.livingDungeons ?? []) {
    const dx = sx(t, d.x);
    const dy = sy(t, d.y);
    const depleted = d.status === 'DEPLETED';
    const primordial = Boolean(d.isPrimordial);
    const sealed = Boolean(d.sealedThreat && !d.sealedThreatAwakened);
    const r = primordial ? 4.6 : depleted ? 3.4 : 4;
    const dId: SpriteId = primordial ? 'ancient_ruin' : 'dungeon';
    const dPx = markerPx(dId, 13, t);
    if (dPx > 0) {
      const dr = dPx * 0.42;
      if (primordial || sealed) {
        ctx.beginPath();
        ctx.arc(dx, dy, (dr + 3) * wave(s, primordial ? 0.004 : 0.005, d.id * (primordial ? 1.3 : 1), primordial ? 0.12 : 0.2), 0, Math.PI * 2);
        ctx.strokeStyle = primordial ? (dark ? 'rgba(253,224,71,0.75)' : 'rgba(161,98,7,0.75)') : dark ? 'rgba(232,121,249,0.7)' : 'rgba(134,25,143,0.65)';
        ctx.lineWidth = 1.2;
        ctx.stroke();
      }
      ctx.globalAlpha = depleted ? 0.5 : 1;
      drawPixelSprite(ctx, dId, dx, dy, dPx, { frame: depleted ? 0 : frameOf(s, dId, d.id * 0.41), halo: nightHalo(s) });
      ctx.globalAlpha = 1;
      s.obstacles.push([dx - dr, dy - dr, dx + dr, dy + dr]);
      continue;
    }
    if (primordial) {
      const p = wave(s, 0.004, d.id * 1.3, 0.12);
      ctx.beginPath();
      ctx.arc(dx, dy, (r + 4) * p, 0, Math.PI * 2);
      ctx.strokeStyle = dark ? 'rgba(253,224,71,0.75)' : 'rgba(161,98,7,0.75)';
      ctx.lineWidth = 1.2;
      ctx.stroke();
    } else if (sealed) {
      ctx.beginPath();
      ctx.arc(dx, dy, (r + 3.5) * wave(s, 0.005, d.id, 0.2), 0, Math.PI * 2);
      ctx.strokeStyle = dark ? 'rgba(232,121,249,0.7)' : 'rgba(134,25,143,0.65)';
      ctx.lineWidth = 1.2;
      ctx.stroke();
    }
    ctx.beginPath();
    if (primordial) {
      ctx.moveTo(dx, dy - r * 1.25);
      ctx.lineTo(dx + r * 0.8, dy - r * 0.15);
      ctx.lineTo(dx + r * 0.95, dy + r * 0.95);
      ctx.lineTo(dx - r * 0.95, dy + r * 0.95);
      ctx.lineTo(dx - r * 0.8, dy - r * 0.15);
    } else {
      ctx.moveTo(dx - r, dy + r * 0.85);
      ctx.lineTo(dx - r, dy - r * 0.25);
      ctx.arc(dx, dy - r * 0.25, r, Math.PI, 0, false);
      ctx.lineTo(dx + r, dy + r * 0.85);
    }
    ctx.closePath();
    ctx.fillStyle = primordial
      ? dark ? '#6d28d9' : '#581c87'
      : depleted
        ? dark ? 'rgba(100,110,125,0.75)' : 'rgba(120,113,108,0.7)'
        : sealed
          ? dark ? '#6b21a8' : '#6b21a8'
          : dark ? '#8a6230' : '#92682e';
    ctx.fill();
    ctx.lineWidth = 1;
    ctx.strokeStyle = s.pal.halo;
    ctx.stroke();
    s.obstacles.push([dx - r - 1, dy - r * 1.3, dx + r + 1, dy + r]);
  }
  ctx.restore();
}

export function drawLineage(s: Scene): void {
  if (!s.selHouse) return;
  const towns = s.frame.settlements.filter((x) => x.status === 'active' && x.house === s.selHouse);
  if (towns.length < 2) return;
  const { ctx, t } = s;
  ctx.save();
  ctx.setLineDash([4, 4]);
  ctx.strokeStyle = s.pal.select;
  ctx.globalAlpha = 0.7;
  ctx.lineWidth = 1.5;
  for (let i = 0; i < towns.length - 1; i++) {
    const ax = sx(t, towns[i].x);
    const ay = sy(t, towns[i].y);
    const bx = sx(t, towns[i + 1].x);
    const by = sy(t, towns[i + 1].y);
    ctx.beginPath();
    ctx.moveTo(ax, ay);
    ctx.quadraticCurveTo((ax + bx) / 2, (ay + by) / 2 - 14, bx, by);
    ctx.stroke();
  }
  ctx.restore();
}

export function drawQuests(s: Scene): void {
  const { ctx, t } = s;
  const dark = isDark(s);
  ctx.save();
  ctx.font = `800 9px ${UI_FONT}`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  for (const q of s.frame.activeQuests ?? []) {
    const qx = sx(t, q.x) + 7;
    const qy = sy(t, q.y) - 9;
    const open = q.status === 'OPEN';
    ctx.globalAlpha = open ? 0.95 : 0.6;
    const qPx = markerPx('quest', 11, t);
    if (qPx > 0) {
      drawPixelSprite(ctx, 'quest', qx, qy, qPx, { halo: nightHalo(s) });
      if (q.failedAttempts > 0) {
        ctx.beginPath();
        ctx.arc(qx, qy, qPx * 0.42 + 1.5, 0, Math.PI * 2);
        ctx.strokeStyle = s.pal.war;
        ctx.lineWidth = 1.4;
        ctx.stroke();
      }
      continue;
    }
    ctx.beginPath();
    ctx.arc(qx, qy, 5.2, 0, Math.PI * 2);
    ctx.fillStyle = q.failedAttempts > 0 ? s.pal.war : open ? s.pal.trade : dark ? '#64748b' : '#78716c';
    ctx.fill();
    ctx.lineWidth = 1;
    ctx.strokeStyle = s.pal.halo;
    ctx.stroke();
    ctx.fillStyle = '#ffffff';
    ctx.fillText('!', qx, qy + 0.5);
  }
  ctx.restore();
}

export function drawParties(s: Scene): void {
  const { ctx, t, pal } = s;
  ctx.save();
  for (const party of s.frame.activeParties ?? []) {
    const px = sx(t, party.x);
    const py = sy(t, party.y);
    const color = party.tier >= 3 ? pal.pact : pal.sea;
    ctx.setLineDash([3, 3]);
    ctx.strokeStyle = color;
    ctx.globalAlpha = 0.45;
    ctx.lineWidth = 1.1;
    ctx.beginPath();
    ctx.moveTo(px, py);
    ctx.lineTo(sx(t, party.targetX), sy(t, party.targetY));
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.globalAlpha = 1;
    const pPx = markerPx('party', 13, t);
    if (pPx > 0) {
      drawPixelSprite(ctx, 'party', px, py, pPx, { frame: frameOf(s, 'party', party.x * 0.23), banner: color, halo: nightHalo(s) });
    } else {
      ctx.beginPath();
      ctx.moveTo(px, py - 4.5);
      ctx.lineTo(px + 4.5, py);
      ctx.lineTo(px, py + 4.5);
      ctx.lineTo(px - 4.5, py);
      ctx.closePath();
      ctx.fillStyle = color;
      ctx.fill();
      ctx.lineWidth = 1.1;
      ctx.strokeStyle = pal.halo;
      ctx.stroke();
    }
    s.labels.push({
      text: `${party.name} · Lv ${Math.round(party.avgLevel)}`,
      x: px,
      y: py,
      font: `600 9.5px ${UI_FONT}`,
      color,
      halo: pal.halo,
      priority: party.tier >= 3 ? 34 : 12,
      offset: 5,
    });
  }
  ctx.restore();
}

// ---- Settlements -----------------------------------------------------------------------------------

function star(ctx: CanvasRenderingContext2D, x: number, y: number, r: number) {
  ctx.beginPath();
  for (let i = 0; i < 10; i++) {
    const a = -Math.PI / 2 + (i * Math.PI) / 5;
    const rr = i % 2 ? r * 0.45 : r;
    if (i) ctx.lineTo(x + Math.cos(a) * rr, y + Math.sin(a) * rr);
    else ctx.moveTo(x + Math.cos(a) * rr, y + Math.sin(a) * rr);
  }
  ctx.closePath();
}

function castle(ctx: CanvasRenderingContext2D, x: number, y: number, r: number) {
  const w = r * 1.7;
  const h = r * 1.35;
  const top = y - h * 0.55;
  const m = w / 5;
  ctx.beginPath();
  ctx.moveTo(x - w / 2, y + h * 0.45);
  ctx.lineTo(x - w / 2, top);
  for (let i = 0; i < 5; i++) {
    const bx = x - w / 2 + i * m;
    ctx.lineTo(bx, i % 2 ? top + m * 0.8 : top);
    ctx.lineTo(bx + m, i % 2 ? top + m * 0.8 : top);
  }
  ctx.lineTo(x + w / 2, y + h * 0.45);
  ctx.closePath();
}

const LABEL_MIN_SCALE: Record<SettlementTier, number> = { capital: 0, city: 0, town: 9, village: 15, hamlet: 24, ruin: 22 };
const LABEL_PRIORITY: Record<SettlementTier, number> = { capital: 80, city: 65, town: 40, village: 22, hamlet: 12, ruin: 8 };

export function drawSettlements(s: Scene): void {
  const { ctx, t, pal } = s;
  const dark = isDark(s);
  const capitals = capitalIds(s.frame.settlements);
  const realmFill = s.mode !== 'terrain';
  const ordered: SettlementFrame[] = [...s.frame.settlements].sort((a, b) => a.population - b.population);
  ctx.save();
  for (const st of ordered) {
    const tier = settlementTier(st, capitals.has(st.id));
    const x = sx(t, st.x);
    const y = sy(t, st.y);
    const r = settlementMarkRadius(tier, t);
    const spx = settlementSpritePx(tier, t);
    const houseMatch = s.selHouse !== null && st.house === s.selHouse;
    const dimmed = s.selHouse !== null && !houseMatch;
    const selected = s.selId === st.id;
    const hovered = s.hoverId === st.id;
    ctx.globalAlpha = dimmed ? 0.25 : 1;
    s.obstacles.push([x - r - 1, y - r - 1, x + r + 1, y + r + 1]);

    if (tier === 'ruin' && spx > 0) {
      ctx.globalAlpha = dimmed ? 0.2 : 0.85;
      drawPixelSprite(ctx, 'ruin', x, y, spx, { halo: nightHalo(s) });
    } else if (tier === 'ruin') {
      ctx.strokeStyle = pal.danger;
      ctx.globalAlpha = dimmed ? 0.2 : 0.7;
      ctx.lineWidth = 1.5;
      cross(ctx, x, y, r * 0.9);
    } else {
      // Status rings (necropolis, dragonbond, mythal, cult), kept thin and close to the symbol.
      if (st.isLichRuled || (st.undeadRatio ?? 0) >= 0.25) {
        ctx.beginPath();
        ctx.arc(x, y, r + 3.5, 0, Math.PI * 2);
        ctx.strokeStyle = dark ? '#34d399' : '#047857';
        ctx.lineWidth = 1.6;
        ctx.stroke();
      }
      if (st.shielded) {
        ctx.beginPath();
        ctx.arc(x, y, r + 5, 0, Math.PI * 2);
        ctx.setLineDash([3, 2.5]);
        ctx.strokeStyle = pal.pact;
        ctx.lineWidth = 1.5;
        ctx.stroke();
        ctx.setLineDash([]);
      }
      if (st.hasMythal) {
        ctx.beginPath();
        ctx.arc(x, y, r + 6.5, 0, Math.PI * 2);
        ctx.strokeStyle = dark ? 'rgba(125,211,252,0.85)' : 'rgba(2,132,199,0.8)';
        ctx.lineWidth = 1.4;
        ctx.stroke();
      }
      if (st.isApocalypticCult) {
        ctx.beginPath();
        ctx.arc(x, y, (r + 4.5) * wave(s, 0.006, st.id, 0.1), 0, Math.PI * 2);
        ctx.setLineDash([3, 2]);
        ctx.strokeStyle = dark ? 'rgba(244,63,94,0.9)' : 'rgba(190,18,60,0.85)';
        ctx.lineWidth = 1.6;
        ctx.stroke();
        ctx.setLineDash([]);
      }

      const realm = realmOf(st);
      const fill = realmFill && realm ? realmColor(realm, s.theme) : pal.ink;
      ctx.lineWidth = 1.3;
      ctx.strokeStyle = pal.halo;
      ctx.fillStyle = fill;
      if (spx > 0) {
        const id = settlementSpriteId(st, tier);
        drawPixelSprite(ctx, id, x, y, spx, {
          frame: frameOf(s, id, st.id * 0.37),
          banner: realm ? realmColor(realm, s.theme) : NEUTRAL_BANNER,
          halo: nightHalo(s),
        });
      } else if (tier === 'capital') {
        star(ctx, x, y, r * 1.15);
        ctx.fillStyle = realmFill && realm ? fill : pal.select;
        ctx.fill();
        ctx.strokeStyle = pal.ink;
        ctx.lineWidth = 1;
        ctx.stroke();
      } else if (tier === 'city') {
        castle(ctx, x, y, r);
        ctx.fill();
        ctx.stroke();
      } else if (tier === 'town') {
        ctx.beginPath();
        ctx.arc(x, y, r, 0, Math.PI * 2);
        ctx.fillStyle = pal.halo;
        ctx.fill();
        ctx.strokeStyle = fill;
        ctx.lineWidth = 1.6;
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(x, y, r * 0.42, 0, Math.PI * 2);
        ctx.fillStyle = fill;
        ctx.fill();
      } else {
        ctx.beginPath();
        ctx.arc(x, y, r, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
      }
    }

    if (selected || hovered || houseMatch) {
      ctx.globalAlpha = 1;
      ctx.beginPath();
      ctx.arc(x, y, r + (selected ? 6 : 4.5), 0, Math.PI * 2);
      ctx.strokeStyle = pal.select;
      ctx.lineWidth = selected ? 2.2 : 1.4;
      ctx.stroke();
    }

    if (dimmed && !selected) continue;
    const forced = selected || hovered || houseMatch;
    if (!forced && t.scale < LABEL_MIN_SCALE[tier]) continue;
    const big = tier === 'capital' || tier === 'city';
    s.labels.push({
      text: st.name,
      x,
      y,
      font: big ? `700 ${tier === 'capital' ? 12.5 : 11.5}px ${ATLAS_FONT}` : `600 10.5px ${UI_FONT}`,
      color: tier === 'ruin' ? pal.danger : pal.labelTown,
      halo: pal.halo,
      priority: forced ? 100 : LABEL_PRIORITY[tier],
      offset: r + 1,
    });
  }
  ctx.restore();
}

// ---- Area labels (continents, realms, rivers, features) -----------------------------------------

export function queueAreaLabels(s: Scene, realms: Array<{ name: string; cx: number; cy: number; tiles: number; color: string }>): void {
  const { t, pal } = s;
  const grid = s.meta.biomeGrid;
  const contSize = Math.max(12, Math.min(26, t.scale * 1.1));
  for (const ct of grid?.continents ?? []) {
    if (ct.isIslet) continue;
    s.labels.push({
      text: spaced(ct.name),
      x: sx(t, ct.centroid[0]),
      y: sy(t, ct.centroid[1]),
      font: `600 ${contSize.toFixed(1)}px ${ATLAS_FONT}`,
      color: pal.labelContinent,
      halo: pal.halo,
      // In Political mode realm names own the land; the continent name yields to them and to icons.
      priority: s.mode === 'political' ? 40 : 90,
      offset: 0,
    });
  }
  for (const r of realms) {
    if (r.tiles < 10) continue;
    s.labels.push({
      text: spaced(r.name),
      x: sx(t, r.cx),
      y: sy(t, r.cy),
      font: `italic 700 ${Math.max(11, Math.min(17, t.scale * 0.8)).toFixed(1)}px ${ATLAS_FONT}`,
      color: r.color,
      halo: pal.halo,
      priority: 95,
      offset: 0,
    });
  }
  if (t.scale >= 11) {
    for (const rv of grid?.rivers ?? []) {
      if (rv.points.length < 4) continue;
      const [mx, my] = pointAlong(rv.points, 0.5);
      s.labels.push({ text: rv.name, x: sx(t, mx), y: sy(t, my), font: `italic 500 10px ${ATLAS_FONT}`, color: pal.river, halo: pal.halo, priority: 30, offset: 4 });
    }
    for (const lk of grid?.lakes ?? []) {
      s.labels.push({ text: lk.name, x: sx(t, lk.center[0]), y: sy(t, lk.center[1]), font: `italic 500 10px ${ATLAS_FONT}`, color: pal.river, halo: pal.halo, priority: 26, offset: 6 });
    }
  }
  for (const f of grid?.canonFeatures ?? []) {
    s.labels.push({ text: f.name, x: sx(t, f.x), y: sy(t, f.y), font: `italic 600 ${t.scale >= 11 ? 11 : 10}px ${ATLAS_FONT}`, color: pal.labelFeature, halo: pal.halo, priority: 35, offset: 0 });
  }
}

// ---- Event pulses ----------------------------------------------------------------------------------

export function drawPulses(s: Scene, pulses: PulseRing[]): PulseRing[] {
  const { ctx, t } = s;
  const alive: PulseRing[] = [];
  ctx.save();
  for (const p of pulses) {
    // rAF timestamps can trail performance.now() at spawn time: clamp so radii never go negative.
    const age = Math.max(0, s.now - p.bornAt);
    if (age > 1200) continue;
    alive.push(p);
    const prog = s.reducedMotion ? 0.55 : age / 1200;
    const r = 5 + prog * (p.impact >= 9 ? 34 : 20);
    const x = sx(t, p.x);
    const y = sy(t, p.y);
    ctx.globalAlpha = (1 - prog) * 0.85;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.strokeStyle = p.color;
    ctx.lineWidth = p.impact >= 9 ? 2.2 : 1.5;
    ctx.stroke();
    if (p.impact >= 10 && prog < 0.8) {
      ctx.font = `700 10px ${ATLAS_FONT}`;
      ctx.textAlign = 'center';
      ctx.fillStyle = p.color;
      ctx.fillText(p.label, x, y - r - 4);
    }
  }
  ctx.restore();
  return alive;
}

// ---- Notable people --------------------------------------------------------------------------------

export interface NotableBadge {
  n: NotableInfo;
  x: number;
  y: number;
  /** On the last badge of a crowded settlement: how many more notables are not drawn. */
  more: number;
}

const BADGES_PER_SETTLEMENT = 3;
const TOP_NOTABLES_ZOOMED_OUT = 12;
const ZOOMED_IN_SCALE = 14;

/** Badge anchors for living notables beside their settlement; drawing and hit-testing both use this. */
export function notableBadges(t: MapTransform, frame: SnapshotFrame, notables: NotableInfo[], year: number): NotableBadge[] {
  if (notables.length === 0) return [];
  const caps = capitalIds(frame.settlements);
  const bySettlement = new Map<number, NotableInfo[]>();
  // Zoomed out, only the most renowned living people get a badge; zooming in reveals the rest.
  const living = notables.filter((n) => n.settlementId !== null && aliveIn(n, year));
  const shownPeople = t.scale >= ZOOMED_IN_SCALE ? living : [...living].sort((a, b) => b.renown - a.renown).slice(0, TOP_NOTABLES_ZOOMED_OUT);
  for (const n of shownPeople) {
    if (n.settlementId === null) continue;
    const list = bySettlement.get(n.settlementId);
    if (list) list.push(n);
    else bySettlement.set(n.settlementId, [n]);
  }
  const out: NotableBadge[] = [];
  for (const st of frame.settlements) {
    const list = bySettlement.get(st.id);
    if (!list || st.status !== 'active') continue;
    list.sort((a, b) => b.renown - a.renown);
    const r = settlementMarkRadius(settlementTier(st, caps.has(st.id)), t);
    const shown = Math.min(BADGES_PER_SETTLEMENT, list.length);
    for (let i = 0; i < shown; i++) {
      out.push({
        n: list[i],
        x: sx(t, st.x) + r + 6 + i * 12,
        y: sy(t, st.y) - r - 5,
        more: i === shown - 1 ? list.length - shown : 0,
      });
    }
  }
  return out;
}

export function drawNotables(s: Scene): void {
  const notables = s.meta.notables ?? [];
  const badges = notableBadges(s.t, s.frame, notables, s.year);
  if (badges.length === 0) return;
  const { ctx, pal } = s;
  ctx.save();
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.lineJoin = 'round';
  for (const b of badges) {
    const { x, y } = b;
    ctx.beginPath();
    ctx.moveTo(x - 5, y - 5);
    ctx.lineTo(x + 5, y - 5);
    ctx.lineTo(x + 5, y + 1);
    ctx.quadraticCurveTo(x + 5, y + 6, x, y + 8);
    ctx.quadraticCurveTo(x - 5, y + 6, x - 5, y + 1);
    ctx.closePath();
    ctx.fillStyle = pal.select;
    ctx.fill();
    ctx.strokeStyle = pal.ink;
    ctx.lineWidth = 1.2;
    ctx.stroke();
    ctx.fillStyle = pal.ink;
    ctx.font = `700 7px ${UI_FONT}`;
    ctx.fillText(b.n.name.charAt(0).toUpperCase(), x, y - 0.5);
    if (b.more > 0) {
      ctx.fillStyle = pal.ink;
      ctx.font = `700 8px ${UI_FONT}`;
      ctx.textAlign = 'left';
      ctx.fillText(`+${b.more}`, x + 7, y);
      ctx.textAlign = 'center';
    }
    s.obstacles.push([x - 6, y - 6, x + 6 + (b.more > 0 ? 14 : 0), y + 9]);
  }
  ctx.restore();
}

// ---- Ambient world effects (art-preview/effects.js draws the strips) ---------------------------------

const FX = {
  flame: { file: 'flame', w: 9, h: 14, n: 8, ms: 100 },
  smoke: { file: 'smoke', w: 17, h: 30, n: 12, ms: 110 },
  smokeNight: { file: 'smoke-night', w: 17, h: 30, n: 12, ms: 110 },
  glint: { file: 'glint', w: 5, h: 5, n: 6, ms: 120 },
} as const;
const CLOUDS = [
  { w: 34, h: 15 },
  { w: 24, h: 12 },
  { w: 42, h: 16 },
];
const fxImages = new Map<string, HTMLImageElement>();
/** Lazily loaded effect image; null until it has finished loading. */
function fxImage(name: string): HTMLImageElement | null {
  let im = fxImages.get(name);
  if (!im) {
    im = new Image();
    im.src = `assets/fx/${name}.png`;
    fxImages.set(name, im);
  }
  return im.complete && im.naturalWidth > 0 ? im : null;
}

/** One frame of a strip, bottom-centre anchored at (x, y), `k` CSS px per art pixel, snapped to device pixels. */
function drawStripFrame(ctx: CanvasRenderingContext2D, name: keyof typeof FX, frame: number, x: number, y: number, k: number): void {
  const f = FX[name];
  const img = fxImage(f.file);
  if (!img) return;
  const dpr = ctx.getTransform().a || 1;
  const w = f.w * k;
  const h = f.h * k;
  ctx.drawImage(img, (frame % f.n) * f.w, 0, f.w, f.h, Math.round((x - w / 2) * dpr) / dpr, Math.round((y - h) * dpr) / dpr, w, h);
}

/**
 * Ambient effects in three passes so they layer correctly: 'ground' (coast glints, volcano smoke) under the
 * markers, 'fire' (burning sites, dragons) above settlements, 'air' (clouds) on top of everything but labels.
 */
export function drawAmbient(s: Scene, pass: 'ground' | 'fire' | 'air'): void {
  const a = s.ambient;
  if (!a) return;
  const { ctx, t } = s;
  const dpr = ctx.getTransform().a || 1;
  const now = s.reducedMotion ? 0 : s.now;
  // Terrain art pixel in CSS px, snapped to whole device pixels (at least one).
  const artDev = (t.scale / a.ppt) * dpr;
  const k = Math.max(1, Math.round(artDev)) / dpr;
  const X = (mx: number) => t.ox + mx * t.scale;
  const Y = (my: number) => t.oy + my * t.scale;
  const vw = ctx.canvas.width / dpr;
  const vh = ctx.canvas.height / dpr;
  const onScreen = (x: number, y: number, m: number) => x > -m && y > -m && x < vw + m && y < vh + m;
  const smokeStrip = isDark(s) ? 'smokeNight' : 'smoke';
  const smoothing = ctx.imageSmoothingEnabled;
  ctx.save();
  ctx.imageSmoothingEnabled = false;

  if (pass === 'ground' && artDev >= 0.75) {
    // Coast glints: each point sparkles for 6 frames out of its own 24-frame cycle.
    a.coast.forEach(([mx, my], i) => {
      const x = X(mx);
      const y = Y(my);
      if (!onScreen(x, y, 8)) return;
      const f = Math.floor(now / FX.glint.ms + hash2(i, 7, a.seed) * 24) % 24;
      if (f < FX.glint.n) drawStripFrame(ctx, 'glint', f, x, y + 2.5 * k, k);
    });
    // Volcano smoke, each plume on its own phase.
    a.volcanoes.forEach(([mx, my], i) => {
      const x = X(mx);
      const y = Y(my);
      if (!onScreen(x, y, 40 * k)) return;
      ctx.globalAlpha = 0.95;
      drawStripFrame(ctx, smokeStrip, Math.floor(now / FX.smoke.ms) + i * 5, x, y + 2 * k, k);
    });
  }

  if (pass === 'fire') {
    // Burning sites: smoke behind three flames, fading out over the four years after the event.
    a.fires.forEach((fire, i) => {
      const x = sx(t, fire.x);
      const y = sy(t, fire.y);
      if (!onScreen(x, y, 40 * k)) return;
      ctx.globalAlpha = Math.max(0, 1 - fire.age / 4);
      const fk = Math.max(k, 1 / dpr);
      drawStripFrame(ctx, smokeStrip, Math.floor(now / FX.smoke.ms) + i * 3, x, y - 4 * fk, fk);
      const tick = Math.floor(now / FX.flame.ms);
      drawStripFrame(ctx, 'flame', tick + i, x - 5 * fk, y + 2 * fk, fk);
      drawStripFrame(ctx, 'flame', tick + i + 3, x + 6 * fk, y + 5 * fk, fk);
      drawStripFrame(ctx, 'flame', tick + i + 6, x + 1 * fk, y + 9 * fk, fk);
    });
    ctx.globalAlpha = 1;

    // Dragons: wyrms circle the volcanoes (or the Ash Corridor) whenever dragons live; migration years add a
    // flight sweeping down the corridor. Each casts a soft shadow on the ground below.
    const dPx = markerPx('dragon', 15, t);
    const dragons: Array<{ x: number; y: number; flip: boolean; phase: number }> = [];
    const pop = s.frame.dragonPopulation ?? 0;
    if (pop > 0) {
      const centres = a.volcanoes.length ? a.volcanoes : [[s.meta.dangerCorridorX + 3, a.height / 2] as [number, number]];
      const count = Math.min(3, 1 + Math.floor(pop / 40));
      for (let i = 0; i < count; i++) {
        const c = centres[(i * 7) % centres.length];
        const ang = (now / 14000) * Math.PI * 2 + i * 2.1;
        dragons.push({ x: c[0] + Math.cos(ang) * 3, y: c[1] - 1 + Math.sin(ang) * 1.8, flip: -Math.sin(ang) < 0, phase: i });
      }
    }
    if (s.frame.migrationYear) {
      for (let i = 0; i < 3; i++) {
        const span = a.height + a.pad * 2;
        dragons.push({ x: s.meta.dangerCorridorX + 2 + i * 3, y: ((now / 1000) * 1.6 + i * (span / 3)) % span - a.pad, flip: i % 2 === 1, phase: i + 3 });
      }
    }
    for (const d of dragons) {
      const x = X(d.x);
      const y = Y(d.y);
      if (!onScreen(x, y, dPx)) continue;
      ctx.fillStyle = 'rgba(16, 22, 34, 0.22)';
      ctx.beginPath();
      ctx.ellipse(x, y + t.scale * 1.2, dPx * 0.38, dPx * 0.12, 0, 0, Math.PI * 2);
      ctx.fill();
      drawPixelSprite(ctx, 'dragon', x, y, dPx, { frame: Math.floor(now / 300 + d.phase) % 2, halo: nightHalo(s), flip: d.flip });
    }
  }

  if (pass === 'air') {
    // Clouds drift west to east high above the map and fade out as you zoom in, so they never hide a city.
    // Dimmer at night: moonlit clouds, not white stickers on a dark map.
    const fade = Math.max(0, Math.min(1, (26 - t.scale) / 12)) * (isDark(s) ? 0.55 : 0.92);
    if (fade > 0) {
      const ck = Math.max(1, Math.round(artDev * 1.5)) / dpr;
      const span = a.width + a.pad * 2 + 8;
      const count = Math.max(4, Math.min(40, Math.round((a.width * a.height) / 300)));
      for (let i = 0; i < count; i++) {
        const kind = i % CLOUDS.length;
        const cloud = fxImage(`cloud${kind}`);
        const shadow = fxImage(`cloud${kind}-shadow`);
        if (!cloud || !shadow) continue;
        const speed = 0.5 + hash2(i, 3, a.seed) * 0.3; // tiles per second
        const mx = ((hash2(i, 1, a.seed) * span + (now / 1000) * speed) % span) - a.pad - 4;
        const my = hash2(i, 2, a.seed) * (a.height + 4) - 2;
        const w = CLOUDS[kind].w * ck;
        const h = CLOUDS[kind].h * ck;
        const x = Math.round(X(mx) * dpr) / dpr;
        const y = Math.round(Y(my) * dpr) / dpr;
        if (!onScreen(x, y, w + t.scale * 2)) continue;
        ctx.globalAlpha = fade;
        ctx.drawImage(shadow, x + t.scale * 0.8, y + t.scale * 1.5, w, h);
        ctx.drawImage(cloud, x, y, w, h);
      }
    }
  }
  ctx.restore();
  ctx.imageSmoothingEnabled = smoothing;
}

// ---- Pirate Havens & Corsair Strongholds -----------------------------------------------------------

export function drawPirateHavens(s: Scene): void {
  const havens = s.meta.pirateHavens ?? [];
  if (havens.length === 0) return;
  const { ctx, t, year } = s;
  const dark = isDark(s);

  ctx.save();
  for (const h of havens) {
    if (h.foundedYear > year) continue;
    if (h.resolvedYear !== null && h.resolvedYear < year) continue;
    if (h.status !== 'ACTIVE' && h.status !== 'PRIVATEER') continue;

    const px = sx(t, h.x);
    const py = sy(t, h.y);
    const r = Math.max(4.5, Math.min(8.5, t.scale * 0.45));
    const isPrivateer = h.status === 'PRIVATEER';
    const cPx = markerPx('ship_corsair', 14, t);
    if (cPx > 0) {
      // Black-sailed corsair ship; a privateer (state-sponsored) haven gets a dashed gold sponsor ring.
      if (isPrivateer) {
        ctx.beginPath();
        ctx.arc(px, py, cPx * 0.5 + 2, 0, Math.PI * 2);
        ctx.strokeStyle = dark ? 'rgba(245, 158, 11, 0.85)' : 'rgba(180, 83, 9, 0.85)';
        ctx.lineWidth = 1.4;
        ctx.setLineDash([3, 2]);
        ctx.stroke();
        ctx.setLineDash([]);
      }
      drawPixelSprite(ctx, 'ship_corsair', px, py, cPx, { frame: frameOf(s, 'ship_corsair', h.x * 0.37 + h.y * 0.11), halo: nightHalo(s) });
    } else {
    // Outer corsair ring
    ctx.beginPath();
    ctx.arc(px, py, r + 2.5, 0, Math.PI * 2);
    ctx.strokeStyle = isPrivateer
      ? (dark ? 'rgba(245, 158, 11, 0.85)' : 'rgba(180, 83, 9, 0.85)')
      : (dark ? 'rgba(239, 68, 68, 0.85)' : 'rgba(185, 28, 28, 0.85)');
    ctx.lineWidth = 1.4;
    ctx.setLineDash([3, 2]);
    ctx.stroke();
    ctx.setLineDash([]);

    // Black corsair medallion + crossed cutlasses X
    ctx.beginPath();
    ctx.arc(px, py, r, 0, Math.PI * 2);
    ctx.fillStyle = dark ? '#18181b' : '#27272a';
    ctx.fill();
    ctx.strokeStyle = isPrivateer ? '#f59e0b' : '#ef4444';
    ctx.lineWidth = 1.5;
    ctx.stroke();

    ctx.strokeStyle = '#fafafa';
    ctx.lineWidth = 1.3;
    cross(ctx, px, py, r * 0.52);
    }

    if (t.scale >= 9) {
      s.labels.push({
        text: `${h.name}${isPrivateer ? ' (Privateer)' : ''}`,
        x: px,
        y: py,
        font: `600 10px ${UI_FONT}`,
        color: isPrivateer ? (dark ? '#fbbf24' : '#92400e') : (dark ? '#fca5a5' : '#991b1b'),
        halo: s.pal.halo,
        priority: 45,
        offset: cPx > 0 ? cPx * 0.45 + 2 : r + 3,
      });
    }
  }
  ctx.restore();
}

// ---- Great Wonders & Multi-Generation Megaprojects -------------------------------------------------

export function drawGreatWonders(s: Scene): void {
  const wonders = s.meta.greatWonders ?? [];
  if (wonders.length === 0) return;
  const { ctx, t, year } = s;
  const dark = isDark(s);

  ctx.save();
  for (const w of wonders) {
    if (w.startedYear > year) continue;
    if (w.status === 'ABANDONED') continue;

    // Offset slightly above-right of settlement dot so Wonder emblem crowns the city cleanly
    const r = Math.max(5.0, Math.min(9.5, t.scale * 0.52));
    const px = sx(t, w.x) + r * 0.85;
    const py = sy(t, w.y) - r * 0.95;

    const isCompleted = w.status === 'COMPLETED';
    const isBuilding = w.status === 'UNDER_CONSTRUCTION';
    const isDamaged = w.status === 'DAMAGED';
    const isRuined = w.status === 'RUINED';

    const gold = w.isForbidden
      ? (dark ? '#c084fc' : '#7e22ce')
      : (dark ? '#fbbf24' : '#b45309');

    if (isCompleted) {
      // Radiant golden aura + crowned diamond spire
      ctx.beginPath();
      ctx.arc(px, py, r + 3.2, 0, Math.PI * 2);
      ctx.fillStyle = w.isForbidden ? 'rgba(168, 85, 247, 0.22)' : 'rgba(245, 158, 11, 0.24)';
      ctx.fill();

      ctx.beginPath();
      ctx.moveTo(px, py - r * 1.05);
      ctx.lineTo(px + r * 0.82, py);
      ctx.lineTo(px, py + r * 0.82);
      ctx.lineTo(px - r * 0.82, py);
      ctx.closePath();
      ctx.fillStyle = gold;
      ctx.fill();
      ctx.strokeStyle = dark ? '#18181b' : '#fffbeb';
      ctx.lineWidth = 1.3;
      ctx.stroke();

      // Inner jewel highlight
      ctx.beginPath();
      ctx.arc(px, py - r * 0.1, r * 0.28, 0, Math.PI * 2);
      ctx.fillStyle = '#fffbeb';
      ctx.fill();
    } else if (isBuilding) {
      // Progress arc around scaffolding marker
      const frac = Math.max(0.08, Math.min(1, w.progress / 100));
      ctx.beginPath();
      ctx.arc(px, py, r, 0, Math.PI * 2);
      ctx.fillStyle = dark ? 'rgba(24, 24, 27, 0.86)' : 'rgba(255, 251, 235, 0.90)';
      ctx.fill();
      ctx.strokeStyle = 'rgba(148, 163, 184, 0.5)';
      ctx.lineWidth = 1.4;
      ctx.stroke();

      ctx.beginPath();
      ctx.arc(px, py, r, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * frac);
      ctx.strokeStyle = w.contestedRace ? '#f97316' : gold;
      ctx.lineWidth = 2.2;
      ctx.stroke();

      // Small upward spire inside
      ctx.beginPath();
      ctx.moveTo(px, py - r * 0.55);
      ctx.lineTo(px + r * 0.45, py + r * 0.42);
      ctx.lineTo(px - r * 0.45, py + r * 0.42);
      ctx.closePath();
      ctx.fillStyle = gold;
      ctx.fill();
    } else if (isDamaged) {
      // Cracked amber-red monument badge
      ctx.beginPath();
      ctx.moveTo(px, py - r * 0.95);
      ctx.lineTo(px + r * 0.78, py);
      ctx.lineTo(px, py + r * 0.78);
      ctx.lineTo(px - r * 0.78, py);
      ctx.closePath();
      ctx.fillStyle = dark ? '#b45309' : '#d97706';
      ctx.fill();
      ctx.strokeStyle = '#ef4444';
      ctx.lineWidth = 1.5;
      ctx.stroke();
    } else if (isRuined) {
      // Enduring Wonder Ruin monolith
      ctx.beginPath();
      ctx.rect(px - r * 0.65, py - r * 0.65, r * 1.3, r * 1.3);
      ctx.fillStyle = dark ? 'rgba(63, 63, 70, 0.88)' : 'rgba(120, 113, 108, 0.85)';
      ctx.fill();
      ctx.strokeStyle = dark ? '#d4a24c' : '#78350f';
      ctx.lineWidth = 1.2;
      ctx.setLineDash([2, 2]);
      ctx.stroke();
      ctx.setLineDash([]);
    }

    if (t.scale >= 10 && (isCompleted || isRuined || w.contestedRace)) {
      const suffix = isRuined ? ' (Ruin)' : isBuilding ? ` (${Math.round(w.progress)}%)` : '';
      s.labels.push({
        text: `★ ${w.name}${suffix}`,
        x: px,
        y: py,
        font: `700 10px ${UI_FONT}`,
        color: isRuined ? (dark ? '#d6d3d1' : '#57534e') : gold,
        halo: s.pal.halo,
        priority: isCompleted ? 62 : 48,
        offset: r + 3,
      });
    }
  }
  ctx.restore();
}

// ---- World Councils & Multilateral Summits ---------------------------------------------------------

export function drawWorldCouncils(s: Scene): void {
  const councils = s.meta.worldCouncils ?? [];
  if (councils.length === 0) return;
  const treaties = s.meta.multilateralTreaties ?? [];
  const activeTreatyByCouncil = new Map<number, boolean>();
  for (const tr of treaties) {
    if (tr.signedYear <= s.year && tr.expiresYear >= s.year) {
      activeTreatyByCouncil.set(tr.councilId, true);
    }
  }

  const { ctx, t, year } = s;
  const dark = isDark(s);

  ctx.save();
  for (const c of councils) {
    if (c.year > year) continue;
    const recent = year - c.year <= 15;
    const hasActiveTreaty = activeTreatyByCouncil.get(c.id) === true;
    if (!recent && !hasActiveTreaty) continue;

    const px = sx(t, c.hostX);
    const py = sy(t, c.hostY);
    const r = Math.max(8.0, Math.min(15.0, t.scale * 0.85));

    // Double multilateral laurel/summit ring
    ctx.beginPath();
    ctx.arc(px, py, r, 0, Math.PI * 2);
    ctx.strokeStyle = c.passed
      ? (dark ? 'rgba(45, 212, 191, 0.85)' : 'rgba(13, 148, 136, 0.85)')
      : (dark ? 'rgba(248, 113, 113, 0.72)' : 'rgba(185, 28, 28, 0.72)');
    ctx.lineWidth = recent ? 2.0 : 1.3;
    ctx.setLineDash([4, 3]);
    ctx.stroke();
    ctx.setLineDash([]);

    if (recent || t.scale >= 10) {
      s.labels.push({
        text: `⚖ ${c.name}`,
        x: px,
        y: py + r + 2,
        font: `600 10px ${UI_FONT}`,
        color: c.passed ? (dark ? '#5eead4' : '#0f766e') : (dark ? '#fca5a5' : '#991b1b'),
        halo: s.pal.halo,
        priority: recent ? 58 : 42,
        offset: 4,
      });
    }
  }
  ctx.restore();
}

// ---- Supernatural Afflictions (Night Courts & Lycanthrope Packs) -----------------------------------

export function drawSupernaturalAfflictions(s: Scene): void {
  const covens = s.meta.vampireCovens ?? [];
  const packs = s.meta.lycanPacks ?? [];
  if (covens.length === 0 && packs.length === 0) return;
  const { ctx, t, year } = s;
  const dark = isDark(s);

  ctx.save();
  // 1. Exposed Vampire Night Courts: crimson crescent badge
  for (const cv of covens) {
    if (cv.status !== 'NIGHT_COURT') continue;
    if (cv.exposedYear !== null && cv.exposedYear > year) continue;
    if (cv.purgedYear !== null && cv.purgedYear < year) continue;

    const r = Math.max(5.0, Math.min(8.5, t.scale * 0.48));
    const px = sx(t, cv.x) - r * 0.9;
    const py = sy(t, cv.y) - r * 0.9;

    ctx.beginPath();
    ctx.arc(px, py, r, 0, Math.PI * 2);
    ctx.fillStyle = dark ? '#1f0b12' : '#450a0a';
    ctx.fill();
    ctx.strokeStyle = '#e11d48';
    ctx.lineWidth = 1.6;
    ctx.stroke();

    // Crimson crescent moon inside medallion
    ctx.beginPath();
    ctx.arc(px - 0.5, py, r * 0.52, 0.35 * Math.PI, 1.65 * Math.PI, false);
    ctx.arc(px + r * 0.22, py, r * 0.42, 1.5 * Math.PI, 0.5 * Math.PI, true);
    ctx.closePath();
    ctx.fillStyle = '#fb7185';
    ctx.fill();

    if (t.scale >= 10) {
      s.labels.push({
        text: `☽ Night Court: ${cv.name}`,
        x: px,
        y: py,
        font: `600 10px ${UI_FONT}`,
        color: dark ? '#fda4af' : '#9f1239',
        halo: s.pal.halo,
        priority: 52,
        offset: r + 3,
      });
    }
  }

  // 2. Active Lycanthrope Packs: silver-blue claw emblem
  for (const pk of packs) {
    if (pk.status === 'PURGED') continue;
    if (pk.foundedYear > year) continue;
    if (pk.purgedYear !== null && pk.purgedYear < year) continue;

    const r = Math.max(4.5, Math.min(8.0, t.scale * 0.45));
    const px = sx(t, pk.x);
    const py = sy(t, pk.y);

    ctx.beginPath();
    ctx.arc(px, py, r, 0, Math.PI * 2);
    ctx.fillStyle = dark ? '#1e293b' : '#334155';
    ctx.fill();
    ctx.strokeStyle = pk.status === 'HOLD_RULED' ? '#f59e0b' : '#94a3b8';
    ctx.lineWidth = 1.5;
    ctx.stroke();

    // Three diagonal silver claw slashes
    ctx.strokeStyle = '#e2e8f0';
    ctx.lineWidth = 1.25;
    for (const dx of [-r * 0.35, 0, r * 0.35]) {
      ctx.beginPath();
      ctx.moveTo(px + dx - r * 0.18, py - r * 0.42);
      ctx.lineTo(px + dx + r * 0.18, py + r * 0.42);
      ctx.stroke();
    }

    if (t.scale >= 10) {
      s.labels.push({
        text: `${pk.name} (${pk.variant})`,
        x: px,
        y: py,
        font: `600 10px ${UI_FONT}`,
        color: dark ? '#cbd5e1' : '#334155',
        halo: s.pal.halo,
        priority: 44,
        offset: r + 3,
      });
    }
  }
  ctx.restore();
}

// ---- Extreme Terrain Mutation Scars & Permanent Map Landmarks --------------------------------------

const SCAR_SPRITE: Record<string, SpriteId> = {
  ARCANE_CRATER: 'scar_arcane_crater',
  DRAGONSCAR: 'scar_dragonscar',
  HELLFIRE_CHASM: 'scar_hellfire_chasm',
  BLIGHTED_OSSUARY: 'scar_ossuary',
  SHATTERED_MONUMENT: 'scar_monument',
  BONEFIELD: 'scar_bonefield',
};
const LANDMARK_SPRITE: Record<string, SpriteId> = {
  ANCIENT_GROVE: 'lm_grove',
  FROST_CROWN: 'lm_frost',
  TITAN_COAST: 'lm_coast',
  SUNKEN_ABYSS: 'lm_abyss',
};

export function drawTerrainScarsAndLandmarks(s: Scene): void {
  const scars = s.meta.terrainScars ?? [];
  const landmarks = s.meta.mapLandmarks ?? [];
  if (scars.length === 0 && landmarks.length === 0) return;

  const { ctx, t, year } = s;
  const dark = isDark(s);

  ctx.save();

  // 1. Dynamic Terrain Mutation Scars (timeline-synced via createdYear <= year)
  for (const sc of scars) {
    if (sc.createdYear > year) continue;
    const px = sx(t, sc.x);
    const py = sy(t, sc.y);
    const rad = Math.max(9, sc.radius * t.scale);
    const alphaScale = sc.healable ? Math.max(0.48, 1 - sc.healedFraction * 0.45) : 1.0;

    if (sc.scarType === 'ARCANE_CRATER') {
      const grad = ctx.createRadialGradient(px, py, rad * 0.1, px, py, rad);
      grad.addColorStop(0, `rgba(167, 139, 250, ${0.46 * alphaScale})`);
      grad.addColorStop(0.55, `rgba(56, 189, 248, ${0.26 * alphaScale})`);
      grad.addColorStop(1, 'rgba(56, 189, 248, 0)');
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(px, py, rad, 0, Math.PI * 2);
      ctx.fill();

      ctx.strokeStyle = `rgba(196, 181, 253, ${0.72 * alphaScale})`;
      ctx.lineWidth = 1.25;
      ctx.setLineDash([4, 3]);
      ctx.beginPath();
      ctx.arc(px, py, rad * 0.62, 0, Math.PI * 2);
      ctx.stroke();
      ctx.setLineDash([]);
    } else if (sc.scarType === 'DRAGONSCAR') {
      const grad = ctx.createRadialGradient(px, py, rad * 0.12, px, py, rad);
      grad.addColorStop(0, `rgba(239, 68, 68, ${0.48 * alphaScale})`);
      grad.addColorStop(0.5, `rgba(234, 88, 12, ${0.30 * alphaScale})`);
      grad.addColorStop(1, 'rgba(28, 25, 23, 0)');
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(px, py, rad, 0, Math.PI * 2);
      ctx.fill();

      // Jagged volcanic fissure veins
      ctx.strokeStyle = `rgba(251, 146, 60, ${0.78 * alphaScale})`;
      ctx.lineWidth = 1.2;
      for (let i = 0; i < 4; i++) {
        const ang = (i * Math.PI) / 2 + 0.4;
        ctx.beginPath();
        ctx.moveTo(px, py);
        ctx.lineTo(px + Math.cos(ang) * rad * 0.42, py + Math.sin(ang) * rad * 0.42);
        ctx.lineTo(px + Math.cos(ang + 0.25) * rad * 0.72, py + Math.sin(ang + 0.25) * rad * 0.72);
        ctx.stroke();
      }
    } else if (sc.scarType === 'HELLFIRE_CHASM') {
      const grad = ctx.createRadialGradient(px, py, rad * 0.08, px, py, rad);
      grad.addColorStop(0, `rgba(127, 29, 29, ${0.58 * alphaScale})`);
      grad.addColorStop(0.5, `rgba(220, 38, 38, ${0.28 * alphaScale})`);
      grad.addColorStop(1, 'rgba(127, 29, 29, 0)');
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(px, py, rad, 0, Math.PI * 2);
      ctx.fill();

      // Brimstone chasm cleft
      ctx.strokeStyle = `rgba(248, 113, 113, ${0.82 * alphaScale})`;
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.moveTo(px - rad * 0.55, py - rad * 0.22);
      ctx.lineTo(px - rad * 0.08, py + rad * 0.06);
      ctx.lineTo(px + rad * 0.55, py + rad * 0.24);
      ctx.stroke();
    } else if (sc.scarType === 'BLIGHTED_OSSUARY') {
      const grad = ctx.createRadialGradient(px, py, rad * 0.1, px, py, rad);
      grad.addColorStop(0, `rgba(45, 212, 191, ${0.34 * alphaScale})`);
      grad.addColorStop(0.6, `rgba(71, 85, 105, ${0.24 * alphaScale})`);
      grad.addColorStop(1, 'rgba(45, 212, 191, 0)');
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(px, py, rad, 0, Math.PI * 2);
      ctx.fill();
    } else if (sc.scarType === 'SHATTERED_MONUMENT') {
      const grad = ctx.createRadialGradient(px, py, rad * 0.12, px, py, rad);
      grad.addColorStop(0, `rgba(217, 119, 6, ${0.32 * alphaScale})`);
      grad.addColorStop(0.65, `rgba(120, 113, 108, ${0.22 * alphaScale})`);
      grad.addColorStop(1, 'rgba(120, 113, 108, 0)');
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(px, py, rad, 0, Math.PI * 2);
      ctx.fill();
    } else {
      // BONEFIELD: ashen memorial haze + subtle crossed spears
      const grad = ctx.createRadialGradient(px, py, rad * 0.1, px, py, rad);
      grad.addColorStop(0, `rgba(148, 163, 184, ${0.34 * alphaScale})`);
      grad.addColorStop(0.6, `rgba(100, 116, 139, ${0.18 * alphaScale})`);
      grad.addColorStop(1, 'rgba(100, 116, 139, 0)');
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(px, py, rad, 0, Math.PI * 2);
      ctx.fill();
    }
    const scPx = markerPx(SCAR_SPRITE[sc.scarType] ?? 'scar_bonefield', 15, t);
    if (scPx > 0) {
      const id = SCAR_SPRITE[sc.scarType] ?? 'scar_bonefield';
      ctx.globalAlpha = alphaScale;
      drawPixelSprite(ctx, id, px, py, scPx, { frame: frameOf(s, id, sc.id * 0.53), halo: nightHalo(s) });
      ctx.globalAlpha = 1;
    }
  }

  // 2. Permanent Map Landmarks (Natural Year 0 + History-Forged when createdYear <= year)
  for (const lm of landmarks) {
    if (lm.createdYear > year) continue;
    const px = sx(t, lm.x);
    const py = sy(t, lm.y);
    const isNat = lm.origin === 'NATURAL';
    const r = Math.max(3.6, Math.min(6.4, t.scale * (isNat ? 0.36 : 0.32)));

    let stroke = '#d4a24c';
    let fill = dark ? '#1f2937' : '#fef3c7';
    let glyph = '✦';
    if (isNat) {
      if (lm.kind === 'ANCIENT_GROVE') { stroke = '#34d399'; fill = dark ? '#064e3b' : '#d1fae5'; glyph = '❖'; }
      else if (lm.kind === 'FROST_CROWN' || lm.kind === 'TITAN_COAST') { stroke = '#38bdf8'; fill = dark ? '#0c4a6e' : '#e0f2fe'; glyph = '▲'; }
      else if (lm.kind === 'SUNKEN_ABYSS') { stroke = '#a78bfa'; fill = dark ? '#2e1065' : '#ede9fe'; glyph = '◈'; }
      else { stroke = '#f59e0b'; fill = dark ? '#451a03' : '#fef3c7'; glyph = '▲'; }
    } else {
      if (lm.kind === 'ARCANE_CRATER') { stroke = '#a78bfa'; fill = '#1e1b4b'; glyph = '✧'; }
      else if (lm.kind === 'DRAGONSCAR') { stroke = '#f97316'; fill = '#431407'; glyph = '◆'; }
      else if (lm.kind === 'HELLFIRE_CHASM') { stroke = '#ef4444'; fill = '#450a0a'; glyph = '◆'; }
      else if (lm.kind === 'BLIGHTED_OSSUARY') { stroke = '#2dd4bf'; fill = '#134e4a'; glyph = '❖'; }
      else if (lm.kind === 'SHATTERED_MONUMENT') { stroke = '#eab308'; fill = '#422006'; glyph = '◈'; }
      else { stroke = '#cbd5e1'; fill = '#1e293b'; glyph = '✕'; }
    }

    const lmId: SpriteId = isNat ? (LANDMARK_SPRITE[lm.kind] ?? 'lm_peak') : (SCAR_SPRITE[lm.kind] ?? 'scar_bonefield');
    const lmPx = markerPx(lmId, 15, t);
    const onScar = !isNat && lm.scarId !== null && scars.some((sc) => sc.id === lm.scarId && sc.createdYear <= year);
    const markR = lmPx > 0 ? lmPx * 0.42 : r;
    if (lmPx > 0) {
      if (!onScar) drawPixelSprite(ctx, lmId, px, py, lmPx, { frame: frameOf(s, lmId, lm.id * 0.47), halo: nightHalo(s) });
    } else {
    // Diamond compass pin for Natural Landmarks, subtle obelisk/diamond for History Landmarks (far zoom)
    ctx.beginPath();
    ctx.moveTo(px, py - r);
    ctx.lineTo(px + r * 0.85, py);
    ctx.lineTo(px, py + r);
    ctx.lineTo(px - r * 0.85, py);
    ctx.closePath();
    ctx.fillStyle = fill;
    ctx.fill();
    ctx.strokeStyle = stroke;
    ctx.lineWidth = isNat ? 1.5 : 1.25;
    ctx.stroke();
    }

    if ((isNat && t.scale >= 8.5) || (!isNat && t.scale >= 10.5)) {
      s.labels.push({
        text: `${glyph} ${lm.name}`,
        x: px,
        y: py,
        font: `${isNat ? '600' : '500'} 10px ${UI_FONT}`,
        color: dark ? stroke : '#1e293b',
        halo: s.pal.halo,
        priority: isNat ? 36 : 30,
        offset: markR + 3,
      });
    }
  }

  ctx.restore();
}
