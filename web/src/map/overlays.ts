import { aliveIn } from '../data/dnd';
import type { NotableInfo, SettlementFrame, SnapshotFrame, ThemeMode, WorldMetadata } from '../data/types';
import { capitalIds, pointAlong, realmOf, settlementRadius, settlementTier, sx, sy, type MapTransform, type SettlementTier } from './geometry';
import type { LabelReq, Rect } from './labels';
import { spaced } from './labels';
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
}

export const DEFAULT_LAYERS: MapLayers = {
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
}

const isDark = (s: Scene) => s.theme === 'dark';
const wave = (s: Scene, speed: number, phase: number, amp: number) =>
  s.reducedMotion ? 1 : 1 - amp + amp * Math.sin(s.now * speed + phase);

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
  // 1. Pre-timeline Ancient Ruins (golden diamond monolith markers)
  for (const r of ruins) {
    const px = sx(t, r.x);
    const py = sy(t, r.y);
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
      const baseR = settlementRadius(settlementTier(st, caps.has(st.id)), t) + 4.5;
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
    ctx.strokeStyle = dark ? '#e879f9' : '#86198f';
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.arc(cx, cy, 5 * p, 0, Math.PI * 2);
    ctx.stroke();
    s.labels.push({ text: 'Abyssal Rift', x: cx, y: cy, font: `italic 600 10px ${ATLAS_FONT}`, color: dark ? '#f5d0fe' : '#701a75', halo: s.pal.halo, priority: 50, offset: 6 });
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
    ctx.globalAlpha = open ? 0.92 : 0.6;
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
    const r = settlementRadius(tier, t);
    const houseMatch = s.selHouse !== null && st.house === s.selHouse;
    const dimmed = s.selHouse !== null && !houseMatch;
    const selected = s.selId === st.id;
    const hovered = s.hoverId === st.id;
    ctx.globalAlpha = dimmed ? 0.25 : 1;
    s.obstacles.push([x - r - 1, y - r - 1, x + r + 1, y + r + 1]);

    if (tier === 'ruin') {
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
      if (tier === 'capital') {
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
    const r = settlementRadius(settlementTier(st, caps.has(st.id)), t);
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
