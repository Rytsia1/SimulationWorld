import { memo, useEffect, useRef, useState } from 'react';
import { getInterpolatedSnapshot, getRecentEventsInWindow } from '../data/timelineIndex';
import {
  getCategoryColor,
  getHouseColor,
  type EventCategory,
  type LivingDungeonFrame,
  type SettlementFrame,
  type SimulationDataset,
  type ThemeMode,
} from '../data/types';

interface WorldMapCanvasProps {
  dataset: SimulationDataset;
  currentYear: number;
  theme: ThemeMode;
  selectedHouse: string | null;
  selectedSettlementId: number | null;
  activeCategories: Set<EventCategory>;
  minImpact: number;
  cinemaMode: boolean;
  onSelectSettlement: (id: number | null) => void;
}

interface PulseRing {
  key: string;
  x: number;
  y: number;
  color: string;
  label: string;
  impact: number;
  bornAt: number;
}

interface HoverInfo {
  settlement: SettlementFrame;
  screenX: number;
  screenY: number;
}

interface HoverDungeonInfo {
  dungeon: LivingDungeonFrame;
  screenX: number;
  screenY: number;
}

const DARK_TERRAIN_COLORS: Record<string, string> = {
  '~': '#0b1119', // OCEAN
  '.': '#1b2621', // PLAINS
  F: '#152e22', // FOREST
  V: '#331919', // VOLCANIC
  T: '#24303e', // TUNDRA
  C: '#1e3239', // COASTAL
  U: '#231d33', // UNDERGROUND
  X: '#2e1629', // CORRUPTED_WASTELAND
};

const PARCHMENT_TERRAIN_COLORS: Record<string, string> = {
  '~': '#d8ccb6', // OCEAN
  '.': '#eee5cf', // PLAINS
  F: '#cdd8ba', // FOREST
  V: '#dfc2b4', // VOLCANIC
  T: '#e6eaee', // TUNDRA
  C: '#d5e1de', // COASTAL
  U: '#d6cee0', // UNDERGROUND
  X: '#cbb1c5', // CORRUPTED_WASTELAND
};

/** Build a cached offscreen Canvas for the 60x60 procedural biome grid (re-rendered only on dataset/theme change). */
function buildTerrainOffscreenCanvas(
  biomeGrid: NonNullable<SimulationDataset['metadata']['biomeGrid']>,
  theme: ThemeMode,
): HTMLCanvasElement {
  const cellPx = 8;
  const off = document.createElement('canvas');
  off.width = biomeGrid.width * cellPx;
  off.height = biomeGrid.height * cellPx;
  const ctx = off.getContext('2d');
  if (!ctx) return off;
  const palette = theme === 'dark' ? DARK_TERRAIN_COLORS : PARCHMENT_TERRAIN_COLORS;
  for (let y = 0; y < biomeGrid.rows.length; y++) {
    const row = biomeGrid.rows[y];
    for (let x = 0; x < row.length; x++) {
      ctx.fillStyle = palette[row[x]] ?? palette['.'];
      ctx.fillRect(x * cellPx, y * cellPx, cellPx, cellPx);
    }
  }
  return off;
}

/** Deterministic organic fantasy coastline polygon fallback when no biomeGrid is present. */
function buildContinentPolygon(seed: number): Array<[number, number]> {
  const pts: Array<[number, number]> = [];
  const count = 48;
  for (let i = 0; i < count; i++) {
    const theta = (i / count) * Math.PI * 2;
    const harmonic1 = Math.sin(theta * 3 + (seed % 17)) * 3.8;
    const harmonic2 = Math.cos(theta * 5 - (seed % 11)) * 2.4;
    const harmonic3 = Math.sin(theta * 7 + (seed % 7)) * 1.4;
    const rx = 44.5 + harmonic1 + harmonic2 * 0.7 + harmonic3;
    const ry = 44.0 + harmonic2 + harmonic1 * 0.5 - harmonic3;
    const x = 51 + Math.cos(theta) * rx;
    const y = 50 + Math.sin(theta) * ry;
    pts.push([Math.max(3, Math.min(97, x)), Math.max(4, Math.min(96, y))]);
  }
  return pts;
}

export const WorldMapCanvas = memo(function WorldMapCanvas({
  dataset,
  currentYear,
  theme,
  selectedHouse,
  selectedSettlementId,
  activeCategories,
  minImpact,
  cinemaMode,
  onSelectSettlement,
}: WorldMapCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [hoverInfo, setHoverInfo] = useState<HoverInfo | null>(null);
  const [hoverDungeon, setHoverDungeon] = useState<HoverDungeonInfo | null>(null);
  const [zoomPct, setZoomPct] = useState(100);

  // Mutable animation & camera refs to keep rendering locked at 60 FPS with zero React re-renders
  const cameraRef = useRef({ zoom: 1, panX: 0, panY: 0 });
  const dragRef = useRef({ active: false, moved: false, startX: 0, startY: 0, origPanX: 0, origPanY: 0 });
  const pulsesRef = useRef<PulseRing[]>([]);
  const seenPulseIdsRef = useRef<Set<string>>(new Set());
  const lastYearRef = useRef<number>(currentYear);
  const hoveredIdRef = useRef<number | null>(null);

  const propsRef = useRef({
    dataset,
    currentYear,
    theme,
    selectedHouse,
    selectedSettlementId,
    activeCategories,
    minImpact,
  });
  propsRef.current = {
    dataset,
    currentYear,
    theme,
    selectedHouse,
    selectedSettlementId,
    activeCategories,
    minImpact,
  };

  const coastlineRef = useRef<Array<[number, number]>>(buildContinentPolygon(dataset.metadata.seed));
  const terrainCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const staticBgCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const staticBgKeyRef = useRef<string>('');

  useEffect(() => {
    coastlineRef.current = buildContinentPolygon(dataset.metadata.seed);
    pulsesRef.current = [];
    seenPulseIdsRef.current.clear();
    cameraRef.current = { zoom: 1, panX: 0, panY: 0 };
    setZoomPct(100);
  }, [dataset]);

  useEffect(() => {
    if (dataset.metadata.biomeGrid && dataset.metadata.biomeGrid.rows.length > 0) {
      terrainCanvasRef.current = buildTerrainOffscreenCanvas(dataset.metadata.biomeGrid, theme);
    } else {
      terrainCanvasRef.current = null;
    }
  }, [dataset, theme]);

  // Spawn visual pulse rings when timeline crosses major events
  useEffect(() => {
    const prev = lastYearRef.current;
    lastYearRef.current = currentYear;
    const windowSize = Math.max(6, Math.min(35, Math.abs(currentYear - prev) + 6));
    const recent = getRecentEventsInWindow(dataset.events, currentYear, windowSize, Math.max(7, minImpact));
    const now = performance.now();

    for (const ev of recent) {
      if (!activeCategories.has(ev.category)) continue;
      if (selectedHouse && ev.houseHint !== selectedHouse) continue;
      if (ev.x === undefined || ev.y === undefined) continue;

      const key = `${ev.id}-${Math.floor(currentYear / 20)}`;
      if (seenPulseIdsRef.current.has(key)) continue;
      seenPulseIdsRef.current.add(key);

      pulsesRef.current.push({
        key,
        x: ev.x,
        y: ev.y,
        color: getCategoryColor(ev.category, theme),
        label: ev.eventType === 'DRAGONBOND_FORGED' ? 'DRAGONBOND' : ev.eventType.replace(/_/g, ' '),
        impact: ev.impactScore,
        bornAt: now,
      });
    }

    if (pulsesRef.current.length > 24) {
      pulsesRef.current = pulsesRef.current.slice(-24);
    }
    if (seenPulseIdsRef.current.size > 600) {
      seenPulseIdsRef.current.clear();
    }
  }, [currentYear, dataset, theme, selectedHouse, activeCategories, minImpact]);

  // Helper: convert world (0..mapW, 0..mapH) <-> screen coordinates
  const getTransform = (width: number, height: number, mapW = dataset.metadata.width, mapH = dataset.metadata.height) => {
    const pad = 28;
    const baseScale = Math.min((width - pad * 2) / Math.max(1, mapW), (height - pad * 2) / Math.max(1, mapH));
    const { zoom, panX, panY } = cameraRef.current;
    const scale = baseScale * zoom;
    const ox = width / 2 - (mapW / 2) * scale + panX;
    const oy = height / 2 - (mapH / 2) * scale + panY;
    return { scale, ox, oy };
  };

  // Main 60 FPS Canvas loop
  useEffect(() => {
    const canvas = canvasRef.current;
    const container = containerRef.current;
    if (!canvas || !container) return;

    let rafId = 0;
    let width = container.clientWidth;
    let height = container.clientHeight;
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    const syncSize = () => {
      width = Math.max(300, container.clientWidth);
      height = Math.max(260, container.clientHeight);
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
    };
    syncSize();

    const ro = new ResizeObserver(syncSize);
    ro.observe(container);

    const draw = (now: number) => {
      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      const {
        dataset: ds,
        currentYear: yr,
        theme: th,
        selectedHouse: selHouse,
        selectedSettlementId: selId,
      } = propsRef.current;

      const isDark = th === 'dark';
      const mapW = ds.metadata.width || 100;
      const mapH = ds.metadata.height || 100;
      const frame = getInterpolatedSnapshot(ds.snapshots, yr);
      const { scale, ox, oy } = getTransform(width, height, mapW, mapH);
      const wx = (x: number) => ox + x * scale;
      const wy = (y: number) => oy + y * scale;

      // 1-3. Composite cached offscreen static map layer (ocean, biome terrain, graticule,
      // and Ash Corridor hatching) — rebuilt ONLY on resize, camera pan/zoom, theme, or map change (8.4).
      const terrainOff = terrainCanvasRef.current;
      const corrX = wx(ds.metadata.dangerCorridorX);
      const eastW = wx(mapW) - corrX;
      const bgKey = `${width}|${height}|${dpr}|${th}|${scale.toFixed(4)}|${ox.toFixed(1)}|${oy.toFixed(1)}|${mapW}|${mapH}|${ds.metadata.dangerCorridorX}|${terrainOff ? 1 : 0}|${ds.metadata.seed}`;

      if (staticBgKeyRef.current !== bgKey || !staticBgCanvasRef.current) {
        const bg = staticBgCanvasRef.current ?? document.createElement('canvas');
        bg.width = Math.floor(width * dpr);
        bg.height = Math.floor(height * dpr);
        const bctx = bg.getContext('2d');
        if (bctx) {
          bctx.setTransform(dpr, 0, 0, dpr, 0, 0);
          bctx.fillStyle = isDark ? '#0b1017' : '#d8ccb6';
          bctx.fillRect(0, 0, width, height);

          bctx.save();
          if (terrainOff) {
            bctx.imageSmoothingEnabled = false;
            bctx.drawImage(terrainOff, ox, oy, mapW * scale, mapH * scale);
            bctx.strokeStyle = isDark ? '#2a3747' : '#9c8665';
            bctx.lineWidth = 1.2;
            bctx.strokeRect(ox, oy, mapW * scale, mapH * scale);
            bctx.beginPath();
            bctx.rect(ox, oy, mapW * scale, mapH * scale);
            bctx.clip();
          } else {
            const poly = coastlineRef.current;
            bctx.beginPath();
            poly.forEach(([px, py], i) => {
              const sx = wx((px / 100) * mapW);
              const sy = wy((py / 100) * mapH);
              if (i === 0) bctx.moveTo(sx, sy);
              else bctx.lineTo(sx, sy);
            });
            bctx.closePath();
            bctx.fillStyle = isDark ? '#151e29' : '#efe6d5';
            bctx.fill();
            bctx.lineWidth = 1.6;
            bctx.strokeStyle = isDark ? '#324256' : '#9c8665';
            bctx.stroke();
            bctx.clip();
          }

          // Subtle cartographic graticule lines
          bctx.strokeStyle = isDark ? 'rgba(94, 118, 148, 0.11)' : 'rgba(105, 86, 60, 0.13)';
          bctx.lineWidth = 1;
          const gridStep = mapW <= 65 ? 12 : 20;
          for (let g = 0; g <= mapW; g += gridStep) {
            bctx.beginPath();
            bctx.moveTo(wx(g), wy(0));
            bctx.lineTo(wx(g), wy(mapH));
            bctx.stroke();
          }
          for (let g = 0; g <= mapH; g += gridStep) {
            bctx.beginPath();
            bctx.moveTo(wx(0), wy(g));
            bctx.lineTo(wx(mapW), wy(g));
            bctx.stroke();
          }

          // Eastern Dragon Migration Corridor shading + diagonal hatching
          bctx.fillStyle = isDark ? 'rgba(185, 45, 40, 0.14)' : 'rgba(173, 40, 36, 0.10)';
          bctx.fillRect(corrX, wy(0), eastW, wy(mapH) - wy(0));
          bctx.strokeStyle = isDark ? 'rgba(224, 79, 71, 0.12)' : 'rgba(173, 40, 36, 0.12)';
          bctx.lineWidth = 1;
          const step = Math.max(12, scale * 2.5);
          for (let hx = corrX - height; hx < corrX + eastW + height; hx += step) {
            bctx.beginPath();
            bctx.moveTo(hx, wy(0));
            bctx.lineTo(hx + height * 0.65, wy(mapH));
            bctx.stroke();
          }
          bctx.restore();
        }
        staticBgCanvasRef.current = bg;
        staticBgKeyRef.current = bgKey;
      }

      if (staticBgCanvasRef.current) {
        ctx.drawImage(staticBgCanvasRef.current, 0, 0, width, height);
      }

      // Clip dynamic foreground overlays (waves, trade routes, settlements, parties) to continent bounds
      ctx.save();
      if (terrainOff) {
        ctx.beginPath();
        ctx.rect(ox, oy, mapW * scale, mapH * scale);
        ctx.clip();
      } else {
        const poly = coastlineRef.current;
        ctx.beginPath();
        poly.forEach(([px, py], i) => {
          const sx = wx((px / 100) * mapW);
          const sy = wy((py / 100) * mapH);
          if (i === 0) ctx.moveTo(sx, sy);
          else ctx.lineTo(sx, sy);
        });
        ctx.closePath();
        ctx.clip();
      }

      // 4. Animated 60-year Dragon Migration Fire-Wave sweep
      const mod60 = yr % 60;
      const isMigrationWave = yr >= 59 && (mod60 <= 4 || mod60 >= 59.5);
      if (isMigrationWave && !reducedMotion) {
        const phase = ((now % 1800) / 1800);
        const elderSurge = Math.round(yr) % 300 === 0 && frame.dragonbondHouses === 0;
        const waveLeft = elderSurge ? wx(0) : corrX;
        const waveWidth = elderSurge ? wx(mapW) - wx(0) : eastW;
        const waveY = wy(0) + phase * (wy(mapH) - wy(0));
        const grad = ctx.createLinearGradient(0, waveY - 42, 0, waveY + 42);
        grad.addColorStop(0, 'rgba(224, 79, 71, 0)');
        grad.addColorStop(0.5, isDark ? 'rgba(235, 95, 58, 0.36)' : 'rgba(190, 52, 34, 0.28)');
        grad.addColorStop(1, 'rgba(224, 79, 71, 0)');
        ctx.fillStyle = grad;
        ctx.fillRect(waveLeft, waveY - 42, waveWidth, 84);
      }

      // Corridor boundary line
      ctx.save();
      ctx.setLineDash([6, 5]);
      ctx.strokeStyle = isDark ? 'rgba(224, 79, 71, 0.72)' : 'rgba(173, 40, 36, 0.68)';
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.moveTo(corrX, wy(0));
      ctx.lineTo(corrX, wy(mapH));
      ctx.stroke();
      ctx.restore();

      ctx.restore(); // end continent clip

      // Corridor & Coast labels
      ctx.font = '600 10px "Plus Jakarta Sans", sans-serif';
      ctx.fillStyle = isDark ? 'rgba(154, 168, 184, 0.78)' : 'rgba(83, 72, 56, 0.82)';
      ctx.textAlign = 'left';
      ctx.fillText('WESTERN FRONTIER', wx(mapW * 0.08), wy(mapH * 0.08));
      ctx.fillStyle = isDark ? 'rgba(240, 134, 128, 0.88)' : 'rgba(156, 36, 32, 0.88)';
      ctx.fillText('DRAGON CORRIDOR', corrX + 8, wy(mapH * 0.08));

      // 5. Unsettled biome landmarks (faint geographic sites)
      for (const r of ds.regions) {
        const rx = wx(r.x);
        const ry = wy(r.y);
        ctx.beginPath();
        ctx.arc(rx, ry, 2.4, 0, Math.PI * 2);
        ctx.fillStyle = isDark ? 'rgba(148, 163, 184, 0.26)' : 'rgba(92, 77, 56, 0.28)';
        ctx.fill();
      }

      // 5.5 Render active Abyssal Rifts & localized wasteland aura at current year
      for (const rift of ds.metadata.rifts ?? []) {
        if (yr < rift.openedYear) continue;
        if (rift.closedYear !== null && yr >= rift.closedYear) continue;
        const rx = wx(rift.x);
        const ry = wy(rift.y);
        const auraR = 3.2 * scale;
        const pulse = reducedMotion ? 1.0 : 0.9 + 0.15 * Math.sin(now * 0.006 + rift.id);
        ctx.save();
        const grad = ctx.createRadialGradient(rx, ry, 2, rx, ry, auraR * pulse);
        grad.addColorStop(0, 'rgba(192, 38, 211, 0.55)');
        grad.addColorStop(0.55, 'rgba(153, 27, 27, 0.25)');
        grad.addColorStop(1, 'rgba(153, 27, 27, 0)');
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(rx, ry, auraR * pulse, 0, Math.PI * 2);
        ctx.fill();

        ctx.strokeStyle = isDark ? '#e879f9' : '#86198f';
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(rx, ry, 6.5 * pulse, 0, Math.PI * 2);
        ctx.stroke();

        ctx.font = '700 9px "Cinzel", Georgia, serif';
        ctx.textAlign = 'center';
        ctx.fillStyle = isDark ? '#f5d0fe' : '#701a75';
        ctx.fillText('ABYSSAL RIFT', rx, ry - 11);
        ctx.restore();
      }

      // 5.55 Render continent-spanning Ley Lines & Ley Nexuses
      for (const ll of ds.metadata.leyLines ?? []) {
        if (!ll.points || ll.points.length < 2) continue;
        ctx.save();
        ctx.strokeStyle = isDark ? 'rgba(129, 140, 248, 0.26)' : 'rgba(79, 70, 229, 0.22)';
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.moveTo(wx(ll.points[0][0]), wy(ll.points[0][1]));
        for (let i = 1; i < ll.points.length; i++) {
          ctx.lineTo(wx(ll.points[i][0]), wy(ll.points[i][1]));
        }
        ctx.stroke();
        ctx.restore();
      }
      for (const nx of ds.metadata.leyNexuses ?? []) {
        const x = wx(nx.x);
        const y = wy(nx.y);
        const glow = reducedMotion ? 1.0 : 0.85 + 0.20 * Math.sin(now * 0.003 + nx.x);
        ctx.save();
        ctx.fillStyle = isDark ? 'rgba(165, 180, 252, 0.72)' : 'rgba(67, 56, 202, 0.65)';
        ctx.beginPath();
        ctx.arc(x, y, 2.8 * glow, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }

      // 5.6 Render active Dead Magic Zones & global Spellplague blue-fire aura
      for (const dmz of ds.metadata.deadMagicZones ?? []) {
        if (yr < dmz.createdYear || yr >= dmz.expiresYear) continue;
        const dx = wx(dmz.x);
        const dy = wy(dmz.y);
        const rad = dmz.radius * scale;
        const pulse = reducedMotion ? 1.0 : 0.94 + 0.06 * Math.sin(now * 0.004 + dmz.id);
        ctx.save();
        const grad = ctx.createRadialGradient(dx, dy, 3, dx, dy, rad * pulse);
        grad.addColorStop(0, isDark ? 'rgba(56, 189, 248, 0.28)' : 'rgba(14, 116, 144, 0.22)');
        grad.addColorStop(0.65, isDark ? 'rgba(30, 58, 138, 0.16)' : 'rgba(30, 64, 175, 0.12)');
        grad.addColorStop(1, 'rgba(30, 58, 138, 0)');
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(dx, dy, rad * pulse, 0, Math.PI * 2);
        ctx.fill();

        ctx.setLineDash([5, 4]);
        ctx.strokeStyle = isDark ? 'rgba(125, 211, 252, 0.78)' : 'rgba(14, 116, 144, 0.75)';
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.arc(dx, dy, rad, 0, Math.PI * 2);
        ctx.stroke();

        ctx.font = '700 9px "Cinzel", Georgia, serif';
        ctx.textAlign = 'center';
        ctx.fillStyle = isDark ? '#bae6fd' : '#155e75';
        ctx.fillText('DEAD MAGIC ZONE', dx, dy - rad * 0.45);
        ctx.restore();
      }

      // 5.65 Render active Wild Magic Zones (chaotic magenta-amber ley storms)
      for (const wmz of ds.metadata.wildMagicZones ?? []) {
        if (yr < wmz.createdYear || yr >= wmz.expiresYear) continue;
        const wxp = wx(wmz.x);
        const wyp = wy(wmz.y);
        const rad = wmz.radius * scale;
        const pulse = reducedMotion ? 1.0 : 0.92 + 0.08 * Math.sin(now * 0.0055 + wmz.id * 1.7);
        ctx.save();
        const grad = ctx.createRadialGradient(wxp, wyp, 2, wxp, wyp, rad * pulse);
        grad.addColorStop(0, isDark ? 'rgba(217, 70, 239, 0.26)' : 'rgba(162, 28, 175, 0.20)');
        grad.addColorStop(0.6, isDark ? 'rgba(245, 158, 11, 0.14)' : 'rgba(217, 119, 6, 0.12)');
        grad.addColorStop(1, 'rgba(217, 70, 239, 0)');
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(wxp, wyp, rad * pulse, 0, Math.PI * 2);
        ctx.fill();

        ctx.setLineDash([3, 3, 7, 3]);
        ctx.strokeStyle = isDark ? 'rgba(232, 121, 249, 0.80)' : 'rgba(147, 51, 234, 0.75)';
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.arc(wxp, wyp, rad, 0, Math.PI * 2);
        ctx.stroke();

        ctx.font = '700 8.5px "Cinzel", Georgia, serif';
        ctx.textAlign = 'center';
        ctx.fillStyle = isDark ? '#f5d0fe' : '#6b21a8';
        ctx.fillText('WILD MAGIC ZONE', wxp, wyp - rad * 0.42);
        ctx.restore();
      }

      const weaveStab = frame.weaveStability ?? 100;
      if (frame.spellplagueActive || weaveStab < 85) {
        ctx.save();
        if (frame.spellplagueActive) {
          ctx.strokeStyle = isDark ? 'rgba(56, 189, 248, 0.55)' : 'rgba(14, 116, 144, 0.45)';
          ctx.lineWidth = 3;
          ctx.strokeRect(ox + 1.5, oy + 1.5, mapW * scale - 3, mapH * scale - 3);
        }
        const badgeText = frame.spellplagueActive
          ? `SPELLPLAGUE · WEAVE ${Math.round(weaveStab)}%`
          : `WEAVE STABILITY ${Math.round(weaveStab)}%`;
        ctx.font = '700 10px "Plus Jakarta Sans", sans-serif';
        const tw = ctx.measureText(badgeText).width;
        const bx = ox + mapW * scale - tw - 24;
        const by = oy + 12;
        ctx.fillStyle = frame.spellplagueActive
          ? (isDark ? 'rgba(12, 74, 110, 0.90)' : 'rgba(224, 242, 254, 0.92)')
          : (isDark ? 'rgba(30, 41, 59, 0.85)' : 'rgba(245, 240, 228, 0.88)');
        ctx.fillRect(bx, by, tw + 16, 22);
        ctx.strokeStyle = frame.spellplagueActive
          ? (isDark ? '#38bdf8' : '#0284c7')
          : (isDark ? '#475569' : '#b5a385');
        ctx.lineWidth = 1;
        ctx.strokeRect(bx, by, tw + 16, 22);
        ctx.fillStyle = frame.spellplagueActive
          ? (isDark ? '#e0f2fe' : '#0c4a6e')
          : (isDark ? '#cbd5e1' : '#443a2b');
        ctx.textAlign = 'left';
        ctx.fillText(badgeText, bx + 8, by + 14.5);
        ctx.restore();
      }

      // 5.8 Render live Inter-Settlement Trade Routes (Land=amber, Sea=cyan, Disrupted=dashed crimson)
      for (const tr of frame.activeTradeRoutes ?? []) {
        const x1 = wx(tr.x1);
        const y1 = wy(tr.y1);
        const x2 = wx(tr.x2);
        const y2 = wy(tr.y2);
        const mx = (x1 + x2) / 2;
        const my = (y1 + y2) / 2 - (tr.mode === 'SEA' ? 16 : 9);
        const isDisrupted = tr.status === 'DISRUPTED';
        const isFocused = selId !== null && (tr.exporterId === selId || tr.importerId === selId);

        ctx.save();
        if (isDisrupted) {
          ctx.setLineDash([4, 4]);
          ctx.strokeStyle = tr.smuggled
            ? (isDark ? 'rgba(192, 132, 252, 0.72)' : 'rgba(126, 34, 206, 0.72)')
            : (isDark ? 'rgba(248, 113, 113, 0.85)' : 'rgba(185, 28, 28, 0.80)');
          ctx.lineWidth = isFocused ? 2.4 : 1.5;
        } else if (tr.mode === 'SEA') {
          ctx.setLineDash([6, 3]);
          ctx.strokeStyle = isFocused
            ? (isDark ? 'rgba(56, 189, 248, 0.90)' : 'rgba(2, 132, 199, 0.90)')
            : (isDark ? 'rgba(56, 189, 248, 0.42)' : 'rgba(3, 105, 161, 0.42)');
          ctx.lineWidth = isFocused ? 2.2 : 1.25;
        } else {
          ctx.strokeStyle = isFocused
            ? (isDark ? 'rgba(251, 191, 36, 0.90)' : 'rgba(180, 83, 9, 0.90)')
            : (isDark ? 'rgba(245, 158, 11, 0.38)' : 'rgba(146, 64, 14, 0.36)');
          ctx.lineWidth = isFocused ? 2.1 : 1.15;
        }

        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.quadraticCurveTo(mx, my, x2, y2);
        ctx.stroke();

        // Midpoint broken X icon for disrupted routes, or subtle commodity tag when selected
        if (isDisrupted) {
          const cx = 0.25 * x1 + 0.5 * mx + 0.25 * x2;
          const cy = 0.25 * y1 + 0.5 * my + 0.25 * y2;
          ctx.setLineDash([]);
          ctx.strokeStyle = isDark ? '#fca5a5' : '#b91c1c';
          ctx.lineWidth = 1.6;
          ctx.beginPath();
          ctx.moveTo(cx - 3.5, cy - 3.5);
          ctx.lineTo(cx + 3.5, cy + 3.5);
          ctx.moveTo(cx + 3.5, cy - 3.5);
          ctx.lineTo(cx - 3.5, cy + 3.5);
          ctx.stroke();
        }
        ctx.restore();
      }

      // 5.85 Render recent Migration & Refugee Arcs with directional arrowheads
      for (const mw of frame.activeMigrations ?? []) {
        const age = Math.max(0, yr - mw.year);
        const alpha = Math.max(0.22, 1.0 - age / 34.0);
        const x1 = wx(mw.x1);
        const y1 = wy(mw.y1);
        const x2 = wx(mw.x2);
        const y2 = wy(mw.y2);
        const dx = x2 - x1;
        const dy = y2 - y1;
        const len = Math.hypot(dx, dy);
        if (len < 4) continue;
        // Offset curve perpendicular to the path so migration arcs never overlap straight trade lines
        const nx = -dy / len;
        const ny = dx / len;
        const lift = Math.min(28, 12 + len * 0.14);
        const mx = (x1 + x2) / 2 + nx * lift;
        const my = (y1 + y2) / 2 + ny * lift;

        const strokeColor = !mw.accepted
          ? (isDark ? `rgba(148, 163, 184, ${(alpha * 0.55).toFixed(2)})` : `rgba(100, 116, 139, ${(alpha * 0.55).toFixed(2)})`)
          : mw.cause === 'ECONOMIC'
            ? (isDark ? `rgba(52, 211, 153, ${(alpha * 0.78).toFixed(2)})` : `rgba(5, 150, 105, ${(alpha * 0.78).toFixed(2)})`)
            : mw.cause === 'DISCRIMINATION'
              ? (isDark ? `rgba(232, 121, 249, ${(alpha * 0.78).toFixed(2)})` : `rgba(162, 28, 175, ${(alpha * 0.78).toFixed(2)})`)
              : (isDark ? `rgba(251, 146, 60, ${(alpha * 0.82).toFixed(2)})` : `rgba(194, 65, 12, ${(alpha * 0.82).toFixed(2)})`);

        ctx.save();
        if (!mw.accepted) {
          ctx.setLineDash([3, 4]);
        } else if (mw.cause === 'ECONOMIC') {
          ctx.setLineDash([5, 3]);
        }
        ctx.strokeStyle = strokeColor;
        ctx.lineWidth = mw.count >= 250 ? 2.1 : 1.45;
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.quadraticCurveTo(mx, my, x2, y2);
        ctx.stroke();

        // Directional arrowhead near destination (t = 0.88)
        const tArr = 0.88;
        const ax = (1 - tArr) * (1 - tArr) * x1 + 2 * (1 - tArr) * tArr * mx + tArr * tArr * x2;
        const ay = (1 - tArr) * (1 - tArr) * y1 + 2 * (1 - tArr) * tArr * my + tArr * tArr * y2;
        const tx = 2 * (1 - tArr) * (mx - x1) + 2 * tArr * (x2 - mx);
        const ty = 2 * (1 - tArr) * (my - y1) + 2 * tArr * (y2 - my);
        const ang = Math.atan2(ty, tx);
        const ah = 5.5;
        ctx.setLineDash([]);
        ctx.fillStyle = strokeColor;
        ctx.beginPath();
        ctx.moveTo(ax, ay);
        ctx.lineTo(ax - ah * Math.cos(ang - 0.48), ay - ah * Math.sin(ang - 0.48));
        ctx.lineTo(ax - ah * Math.cos(ang + 0.48), ay - ah * Math.sin(ang + 0.48));
        ctx.closePath();
        ctx.fill();

        // Golden cultural exchange spark at midpoint when newcomers shared craft/culture
        if (mw.culturalExchange) {
          const cx = 0.25 * x1 + 0.5 * mx + 0.25 * x2;
          const cy = 0.25 * y1 + 0.5 * my + 0.25 * y2;
          ctx.beginPath();
          ctx.arc(cx, cy, 2.6, 0, Math.PI * 2);
          ctx.fillStyle = isDark ? `rgba(253, 224, 71, ${alpha.toFixed(2)})` : `rgba(202, 138, 4, ${alpha.toFixed(2)})`;
          ctx.fill();
        }
        ctx.restore();
      }

      // 5.9 Render permanent Living Dungeon / Ruin Layer nodes (never vanish from the map)
      for (const d of frame.livingDungeons ?? []) {
        const dx = wx(d.x);
        const dy = wy(d.y);
        const isDepleted = d.status === 'DEPLETED';
        const isPrimordial = Boolean(d.isPrimordial);
        const hasSeal = Boolean(d.sealedThreat && !d.sealedThreatAwakened);
        const r = isPrimordial ? (isDepleted ? 5.2 : 6.4) : (isDepleted ? 4.4 : 5.4);

        ctx.save();
        if (isPrimordial) {
          const pulse = reducedMotion ? 1.0 : 0.88 + 0.16 * Math.sin(now * 0.004 + d.id * 1.3);
          const halo = ctx.createRadialGradient(dx, dy, 1, dx, dy, (r + 8.5) * pulse);
          halo.addColorStop(0, isDark ? 'rgba(250, 204, 21, 0.34)' : 'rgba(202, 138, 4, 0.28)');
          halo.addColorStop(0.55, isDark ? 'rgba(168, 85, 247, 0.22)' : 'rgba(126, 34, 206, 0.18)');
          halo.addColorStop(1, 'rgba(168, 85, 247, 0)');
          ctx.fillStyle = halo;
          ctx.beginPath();
          ctx.arc(dx, dy, (r + 8.5) * pulse, 0, Math.PI * 2);
          ctx.fill();

          ctx.beginPath();
          ctx.arc(dx, dy, (r + 4.4) * pulse, 0, Math.PI * 2);
          ctx.strokeStyle = isDark ? 'rgba(253, 224, 71, 0.82)' : 'rgba(161, 98, 7, 0.80)';
          ctx.lineWidth = 1.4;
          ctx.stroke();
        } else if (hasSeal) {
          const pulse = reducedMotion ? 1.0 : 0.85 + 0.25 * Math.sin(now * 0.005 + d.id);
          ctx.beginPath();
          ctx.arc(dx, dy, (r + 3.8) * pulse, 0, Math.PI * 2);
          ctx.strokeStyle = isDark ? 'rgba(232, 121, 249, 0.72)' : 'rgba(134, 25, 143, 0.68)';
          ctx.lineWidth = 1.4;
          ctx.stroke();
        }
        // Ancient ruin stone arch / primordial obelisk marker
        ctx.beginPath();
        if (isPrimordial) {
          ctx.moveTo(dx, dy - r * 1.25);
          ctx.lineTo(dx + r * 0.82, dy - r * 0.15);
          ctx.lineTo(dx + r * 0.95, dy + r * 0.95);
          ctx.lineTo(dx - r * 0.95, dy + r * 0.95);
          ctx.lineTo(dx - r * 0.82, dy - r * 0.15);
        } else {
          ctx.moveTo(dx - r, dy + r * 0.85);
          ctx.lineTo(dx - r, dy - r * 0.25);
          ctx.arc(dx, dy - r * 0.25, r, Math.PI, 0, false);
          ctx.lineTo(dx + r, dy + r * 0.85);
        }
        ctx.closePath();
        ctx.fillStyle = isPrimordial
          ? (isDark ? 'rgba(109, 40, 217, 0.92)' : 'rgba(88, 28, 135, 0.90)')
          : isDepleted
            ? (isDark ? 'rgba(71, 85, 105, 0.70)' : 'rgba(120, 113, 108, 0.65)')
            : hasSeal
              ? (isDark ? 'rgba(88, 28, 135, 0.88)' : 'rgba(107, 33, 168, 0.85)')
              : (isDark ? 'rgba(120, 82, 34, 0.85)' : 'rgba(146, 104, 46, 0.85)');
        ctx.fill();
        ctx.lineWidth = isPrimordial ? 1.5 : 1.1;
        ctx.strokeStyle = isPrimordial
          ? (isDark ? '#fde047' : '#ca8a04')
          : isDepleted
            ? (isDark ? '#94a3b8' : '#57534e')
            : hasSeal
              ? (isDark ? '#f0abfc' : '#581c87')
              : (isDark ? '#fcd34d' : '#78350f');
        ctx.stroke();
        ctx.restore();
      }

      // 6. Dynastic Lineage connecting arcs when a House filter is active
      if (selHouse) {
        const houseTowns = frame.settlements.filter(
          (s) => s.status === 'active' && s.house === selHouse,
        );
        if (houseTowns.length >= 2) {
          ctx.save();
          ctx.setLineDash([4, 4]);
          ctx.strokeStyle = isDark ? 'rgba(212, 162, 76, 0.65)' : 'rgba(140, 90, 16, 0.65)';
          ctx.lineWidth = 1.5;
          for (let i = 0; i < houseTowns.length - 1; i++) {
            const a = houseTowns[i];
            const b = houseTowns[i + 1];
            const ax = wx(a.x);
            const ay = wy(a.y);
            const bx = wx(b.x);
            const by = wy(b.y);
            const mx = (ax + bx) / 2;
            const my = (ay + by) / 2 - 14;
            ctx.beginPath();
            ctx.moveTo(ax, ay);
            ctx.quadraticCurveTo(mx, my, bx, by);
            ctx.stroke();
          }
          ctx.restore();
        }
      }

      // 7. Settlement nodes (ruins first, then active cities)
      const ruins = frame.settlements.filter((s) => s.status === 'destroyed');
      const active = frame.settlements.filter((s) => s.status === 'active');

      for (const s of ruins) {
        const sx = wx(s.x);
        const sy = wy(s.y);
        const dimmed = selHouse !== null && s.house !== selHouse;
        ctx.save();
        ctx.globalAlpha = dimmed ? 0.2 : 0.68;
        ctx.strokeStyle = isDark ? '#e04f47' : '#ad2824';
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.moveTo(sx - 4, sy - 4);
        ctx.lineTo(sx + 4, sy + 4);
        ctx.moveTo(sx + 4, sy - 4);
        ctx.lineTo(sx - 4, sy + 4);
        ctx.stroke();
        ctx.restore();
      }

      // 7.4 Render live World-Driven Quest Board markers ('!' badges for OPEN & CLAIMED quests)
      for (const q of frame.activeQuests ?? []) {
        const qx = wx(q.x);
        const qy = wy(q.y);
        const isEscalated = q.failedAttempts > 0;
        const isOpen = q.status === 'OPEN';
        ctx.save();
        ctx.globalAlpha = isOpen ? 0.92 : 0.62;
        ctx.beginPath();
        ctx.arc(qx, qy - 12, 6.2, 0, Math.PI * 2);
        ctx.fillStyle = isEscalated
          ? (isDark ? 'rgba(220, 38, 38, 0.92)' : 'rgba(185, 28, 28, 0.92)')
          : isOpen
            ? (isDark ? 'rgba(245, 158, 11, 0.92)' : 'rgba(180, 83, 9, 0.92)')
            : (isDark ? 'rgba(100, 116, 139, 0.85)' : 'rgba(120, 113, 108, 0.85)');
        ctx.fill();
        ctx.lineWidth = 1;
        ctx.strokeStyle = isDark ? '#0b1017' : '#fffdf8';
        ctx.stroke();

        ctx.font = '800 9.5px "Plus Jakarta Sans", sans-serif';
        ctx.textAlign = 'center';
        ctx.fillStyle = '#ffffff';
        ctx.fillText('!', qx, qy - 8.5);
        ctx.restore();
      }




      for (const s of active) {
        const sx = wx(s.x);
        const sy = wy(s.y);
        const radius = Math.max(4.5, Math.min(20, 3.6 + Math.sqrt(s.population) * 0.145)) * Math.sqrt(cameraRef.current.zoom);
        const color = getHouseColor(s.house, th);
        const isHouseMatch = selHouse !== null && s.house === selHouse;
        const dimmed = selHouse !== null && !isHouseMatch;
        const isSelected = selId === s.id;
        const isHovered = hoveredIdRef.current === s.id;

        ctx.save();
        ctx.globalAlpha = dimmed ? 0.22 : 1;

        // Eerie emerald/necrotic halo for Lich-ruled & Necropolis settlements
        const undeadPct = s.undeadRatio ?? 0;
        if (s.isLichRuled || undeadPct >= 0.25) {
          const necroPulse = reducedMotion ? 1.0 : 0.92 + 0.10 * Math.sin(now * 0.005 + s.id);
          const haloR = (radius + 9 + undeadPct * 7) * necroPulse;
          const nGrad = ctx.createRadialGradient(sx, sy, radius * 0.8, sx, sy, haloR);
          nGrad.addColorStop(0, isDark ? 'rgba(16, 185, 129, 0.45)' : 'rgba(5, 150, 105, 0.35)');
          nGrad.addColorStop(1, 'rgba(16, 185, 129, 0)');
          ctx.fillStyle = nGrad;
          ctx.beginPath();
          ctx.arc(sx, sy, haloR, 0, Math.PI * 2);
          ctx.fill();

          ctx.beginPath();
          ctx.arc(sx, sy, radius + 3.8, 0, Math.PI * 2);
          ctx.strokeStyle = isDark ? '#34d399' : '#047857';
          ctx.lineWidth = 2;
          ctx.stroke();
        }

        // Golden Dragonbond shield ring (purposeful signal for active Dragonbond protection)
        if (s.shielded) {
          ctx.beginPath();
          ctx.arc(sx, sy, radius + 4.5, 0, Math.PI * 2);
          ctx.strokeStyle = isDark ? '#e6b85c' : '#9a6518';
          ctx.lineWidth = 2;
          ctx.setLineDash([4, 3]);
          ctx.stroke();
          ctx.setLineDash([]);
        }

        // Crystalline Mythal magical protective dome
        if (s.hasMythal) {
          ctx.beginPath();
          ctx.arc(sx, sy, radius + 6.5, 0, Math.PI * 2);
          ctx.strokeStyle = isDark ? 'rgba(125, 211, 252, 0.88)' : 'rgba(2, 132, 199, 0.85)';
          ctx.lineWidth = 2.0;
          ctx.stroke();
        }

        // Crimson pulsing Apocalyptic Cult halo
        if (s.isApocalypticCult) {
          const cultPulse = reducedMotion ? 1.0 : 0.90 + 0.14 * Math.sin(now * 0.006 + s.id);
          ctx.beginPath();
          ctx.arc(sx, sy, (radius + 5.5) * cultPulse, 0, Math.PI * 2);
          ctx.strokeStyle = isDark ? 'rgba(244, 63, 94, 0.92)' : 'rgba(190, 18, 60, 0.88)';
          ctx.lineWidth = 2.2;
          ctx.setLineDash([3, 2]);
          ctx.stroke();
          ctx.setLineDash([]);
        }

        // Lineage highlight or selection halo
        if (isSelected || isHouseMatch || isHovered) {
          ctx.beginPath();
          ctx.arc(sx, sy, radius + (isSelected ? 7.5 : 5.5), 0, Math.PI * 2);
          ctx.strokeStyle = isSelected
            ? isDark ? '#ffffff' : '#211c14'
            : isDark ? '#d4a24c' : '#8c5a10';
          ctx.lineWidth = isSelected ? 2 : 1.5;
          ctx.stroke();
        }

        // Core city circle
        ctx.beginPath();
        ctx.arc(sx, sy, radius, 0, Math.PI * 2);
        ctx.fillStyle = color;
        ctx.fill();
        ctx.lineWidth = 1.4;
        ctx.strokeStyle = isDark ? '#0c1117' : '#f6efe2';
        ctx.stroke();

        // City label (show when zoomed, large city, hovered, selected, or lineage-matched)
        const showLabel =
          !dimmed &&
          (cameraRef.current.zoom >= 1.15 ||
            radius >= 7.5 ||
            isSelected ||
            isHovered ||
            isHouseMatch ||
            active.length <= 8);

        if (showLabel) {
          ctx.font = `${isSelected || isHouseMatch ? '700' : '600'} 10.5px "Plus Jakarta Sans", sans-serif`;
          ctx.textAlign = 'center';
          const labelY = sy - radius - 6;
          ctx.fillStyle = isDark ? 'rgba(12, 17, 23, 0.78)' : 'rgba(246, 239, 226, 0.84)';
          const tw = ctx.measureText(s.name).width;
          ctx.fillRect(sx - tw / 2 - 4, labelY - 9.5, tw + 8, 12.5);
          ctx.fillStyle = isDark ? '#edf2f7' : '#211c14';
          ctx.fillText(s.name, sx, labelY);
        }

        ctx.restore();
      }

      // 7.4 Render live World-Driven Quest Board markers ('!' badges for OPEN & CLAIMED quests)
      for (const q of frame.activeQuests ?? []) {
        const qx = wx(q.x);
        const qy = wy(q.y);
        const isEscalated = q.failedAttempts > 0;
        const isOpen = q.status === 'OPEN';
        ctx.save();
        ctx.globalAlpha = isOpen ? 0.92 : 0.62;
        ctx.beginPath();
        ctx.arc(qx, qy - 12, 6.2, 0, Math.PI * 2);
        ctx.fillStyle = isEscalated
          ? (isDark ? 'rgba(220, 38, 38, 0.92)' : 'rgba(185, 28, 28, 0.92)')
          : isOpen
            ? (isDark ? 'rgba(245, 158, 11, 0.92)' : 'rgba(180, 83, 9, 0.92)')
            : (isDark ? 'rgba(100, 116, 139, 0.85)' : 'rgba(120, 113, 108, 0.85)');
        ctx.fill();
        ctx.lineWidth = 1;
        ctx.strokeStyle = isDark ? '#0b1017' : '#fffdf8';
        ctx.stroke();

        ctx.font = '800 9.5px "Plus Jakarta Sans", sans-serif';
        ctx.textAlign = 'center';
        ctx.fillStyle = '#ffffff';
        ctx.fillText('!', qx, qy - 8.5);
        ctx.restore();
      }

      // 7.4 Render live World-Driven Quest Board markers ('!' badges for OPEN & CLAIMED quests)
      for (const q of frame.activeQuests ?? []) {
        const qx = wx(q.x);
        const qy = wy(q.y);
        const isEscalated = q.failedAttempts > 0;
        const isOpen = q.status === 'OPEN';
        ctx.save();
        ctx.globalAlpha = isOpen ? 0.92 : 0.62;
        ctx.beginPath();
        ctx.arc(qx, qy - 12, 6.2, 0, Math.PI * 2);
        ctx.fillStyle = isEscalated
          ? (isDark ? 'rgba(220, 38, 38, 0.92)' : 'rgba(185, 28, 28, 0.92)')
          : isOpen
            ? (isDark ? 'rgba(245, 158, 11, 0.92)' : 'rgba(180, 83, 9, 0.92)')
            : (isDark ? 'rgba(100, 116, 139, 0.85)' : 'rgba(120, 113, 108, 0.85)');
        ctx.fill();
        ctx.lineWidth = 1;
        ctx.strokeStyle = isDark ? '#0b1017' : '#fffdf8';
        ctx.stroke();

        ctx.font = '800 9.5px "Plus Jakarta Sans", sans-serif';
        ctx.textAlign = 'center';
        ctx.fillStyle = '#ffffff';
        ctx.fillText('!', qx, qy - 8.5);
        ctx.restore();
      }

      // 7.4 Render live World-Driven Quest Board markers ('!' badges for OPEN & CLAIMED quests)
      for (const q of frame.activeQuests ?? []) {
        const qx = wx(q.x);
        const qy = wy(q.y);
        const isEscalated = q.failedAttempts > 0;
        const isOpen = q.status === 'OPEN';
        ctx.save();
        ctx.globalAlpha = isOpen ? 0.92 : 0.62;
        ctx.beginPath();
        ctx.arc(qx, qy - 12, 6.2, 0, Math.PI * 2);
        ctx.fillStyle = isEscalated
          ? (isDark ? 'rgba(220, 38, 38, 0.92)' : 'rgba(185, 28, 28, 0.92)')
          : isOpen
            ? (isDark ? 'rgba(245, 158, 11, 0.92)' : 'rgba(180, 83, 9, 0.92)')
            : (isDark ? 'rgba(100, 116, 139, 0.85)' : 'rgba(120, 113, 108, 0.85)');
        ctx.fill();
        ctx.lineWidth = 1;
        ctx.strokeStyle = isDark ? '#0b1017' : '#fffdf8';
        ctx.stroke();

        ctx.font = '800 9.5px "Plus Jakarta Sans", sans-serif';
        ctx.textAlign = 'center';
        ctx.fillStyle = '#ffffff';
        ctx.fillText('!', qx, qy - 8.5);
        ctx.restore();
      }

      // 7.5 Render active cross-race Adventuring Parties gliding across the 60x60 map
      for (const party of frame.activeParties ?? []) {
        const px = wx(party.x);
        const py = wy(party.y);
        const tx = wx(party.targetX);
        const ty = wy(party.targetY);
        const tierColor =
          party.tier >= 3
            ? (isDark ? '#facc15' : '#a16207')
            : (isDark ? '#38bdf8' : '#0369a1');

        ctx.save();
        // Faint dashed quest travel vector
        ctx.setLineDash([3, 3]);
        ctx.strokeStyle = isDark ? 'rgba(250, 204, 21, 0.35)' : 'rgba(161, 98, 7, 0.35)';
        ctx.lineWidth = 1.1;
        ctx.beginPath();
        ctx.moveTo(px, py);
        ctx.lineTo(tx, ty);
        ctx.stroke();
        ctx.setLineDash([]);

        // Diamond compass hero marker
        const sz = 4.8;
        ctx.beginPath();
        ctx.moveTo(px, py - sz);
        ctx.lineTo(px + sz, py);
        ctx.lineTo(px, py + sz);
        ctx.lineTo(px - sz, py);
        ctx.closePath();
        ctx.fillStyle = tierColor;
        ctx.fill();
        ctx.lineWidth = 1.2;
        ctx.strokeStyle = isDark ? '#0b1017' : '#fffdf8';
        ctx.stroke();

        // Compact label when zoomed or high-tier legends
        if (cameraRef.current.zoom >= 1.1 || party.tier >= 3) {
          const tag = `${party.name} · Lv ${Math.round(party.avgLevel)}`;
          ctx.font = '600 9px "Plus Jakarta Sans", sans-serif';
          ctx.textAlign = 'center';
          const tw = ctx.measureText(tag).width;
          ctx.fillStyle = isDark ? 'rgba(12, 17, 23, 0.78)' : 'rgba(250, 245, 234, 0.86)';
          ctx.fillRect(px - tw / 2 - 3, py + 7, tw + 6, 11.5);
          ctx.fillStyle = tierColor;
          ctx.fillText(tag, px, py + 15.5);
        }
        ctx.restore();
      }






      // 8. Expanding event pulse rings
      const durationMs = 1200;
      const alivePulses: PulseRing[] = [];
      for (const p of pulsesRef.current) {
        const age = now - p.bornAt;
        if (age > durationMs) continue;
        alivePulses.push(p);
        const progress = reducedMotion ? 0.55 : age / durationMs;
        const alpha = 1 - progress;
        const maxR = p.impact >= 9 ? 44 : 28;
        const curR = 6 + progress * maxR;
        const px = wx(p.x);
        const py = wy(p.y);

        ctx.save();
        ctx.globalAlpha = alpha * 0.9;
        ctx.beginPath();
        ctx.arc(px, py, curR, 0, Math.PI * 2);
        ctx.strokeStyle = p.color;
        ctx.lineWidth = p.impact >= 9 ? 2.6 : 1.8;
        ctx.stroke();

        if (p.impact >= 9 && progress < 0.85) {
          ctx.font = '700 9.5px "Cinzel", Georgia, serif';
          ctx.textAlign = 'center';
          ctx.fillStyle = p.color;
          ctx.fillText(p.label, px, py - curR - 4);
        }
        ctx.restore();
      }

      // 7.4 Render live World-Driven Quest Board markers ('!' badges for OPEN & CLAIMED quests)
      for (const q of frame.activeQuests ?? []) {
        const qx = wx(q.x);
        const qy = wy(q.y);
        const isEscalated = q.failedAttempts > 0;
        const isOpen = q.status === 'OPEN';
        ctx.save();
        ctx.globalAlpha = isOpen ? 0.92 : 0.62;
        ctx.beginPath();
        ctx.arc(qx, qy - 12, 6.2, 0, Math.PI * 2);
        ctx.fillStyle = isEscalated
          ? (isDark ? 'rgba(220, 38, 38, 0.92)' : 'rgba(185, 28, 28, 0.92)')
          : isOpen
            ? (isDark ? 'rgba(245, 158, 11, 0.92)' : 'rgba(180, 83, 9, 0.92)')
            : (isDark ? 'rgba(100, 116, 139, 0.85)' : 'rgba(120, 113, 108, 0.85)');
        ctx.fill();
        ctx.lineWidth = 1;
        ctx.strokeStyle = isDark ? '#0b1017' : '#fffdf8';
        ctx.stroke();

        ctx.font = '800 9.5px "Plus Jakarta Sans", sans-serif';
        ctx.textAlign = 'center';
        ctx.fillStyle = '#ffffff';
        ctx.fillText('!', qx, qy - 8.5);
        ctx.restore();
      }



      pulsesRef.current = alivePulses;

      // 9. Minimal cartographic compass rose in bottom-left corner
      const cx = 34;
      const cy = height - 34;
      ctx.save();
      ctx.strokeStyle = isDark ? 'rgba(212, 162, 76, 0.45)' : 'rgba(110, 74, 22, 0.52)';
      ctx.fillStyle = isDark ? 'rgba(212, 162, 76, 0.72)' : 'rgba(110, 74, 22, 0.8)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.arc(cx, cy, 14, 0, Math.PI * 2);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(cx, cy - 11);
      ctx.lineTo(cx + 3, cy);
      ctx.lineTo(cx, cy + 11);
      ctx.lineTo(cx - 3, cy);
      ctx.closePath();
      ctx.stroke();
      ctx.font = '700 8px "Cinzel", serif';
      ctx.textAlign = 'center';
      ctx.fillText('N', cx, cy - 17);
      ctx.restore();

      rafId = requestAnimationFrame(draw);
    };

    rafId = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(rafId);
      ro.disconnect();
    };
  }, []);

  // Hit-test settlement under pointer
  const findSettlementAt = (clientX: number, clientY: number): { s: SettlementFrame; sx: number; sy: number } | null => {
    const canvas = canvasRef.current;
    if (!canvas) return null;
    const rect = canvas.getBoundingClientRect();
    const px = clientX - rect.left;
    const py = clientY - rect.top;
    const { scale, ox, oy } = getTransform(rect.width, rect.height);
    const frame = getInterpolatedSnapshot(dataset.snapshots, currentYear);

    let best: { s: SettlementFrame; sx: number; sy: number; dist: number } | null = null;
    for (const s of frame.settlements) {
      const sx = ox + s.x * scale;
      const sy = oy + s.y * scale;
      const baseR =
        s.status === 'active'
          ? Math.max(8, Math.min(24, 5 + Math.sqrt(s.population) * 0.145) * Math.sqrt(cameraRef.current.zoom))
          : 9;
      const dist = Math.hypot(px - sx, py - sy);
      if (dist <= baseR + 4 && (!best || dist < best.dist)) {
        best = { s, sx, sy, dist };
      }
    }
    return best ? { s: best.s, sx: best.sx, sy: best.sy } : null;
  };

  const findDungeonAt = (clientX: number, clientY: number): { d: LivingDungeonFrame; sx: number; sy: number } | null => {
    const canvas = canvasRef.current;
    if (!canvas) return null;
    const rect = canvas.getBoundingClientRect();
    const px = clientX - rect.left;
    const py = clientY - rect.top;
    const { scale, ox, oy } = getTransform(rect.width, rect.height);
    const frame = getInterpolatedSnapshot(dataset.snapshots, currentYear);

    let best: { d: LivingDungeonFrame; sx: number; sy: number; dist: number } | null = null;
    for (const d of frame.livingDungeons ?? []) {
      const sx = ox + d.x * scale;
      const sy = oy + d.y * scale;
      const dist = Math.hypot(px - sx, py - sy);
      if (dist <= 10 && (!best || dist < best.dist)) {
        best = { d, sx, sy, dist };
      }
    }
    return best ? { d: best.d, sx: best.sx, sy: best.sy } : null;
  };

  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    e.currentTarget.setPointerCapture(e.pointerId);
    dragRef.current = {
      active: true,
      moved: false,
      startX: e.clientX,
      startY: e.clientY,
      origPanX: cameraRef.current.panX,
      origPanY: cameraRef.current.panY,
    };
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (dragRef.current.active) {
      const dx = e.clientX - dragRef.current.startX;
      const dy = e.clientY - dragRef.current.startY;
      if (Math.hypot(dx, dy) > 4) {
        dragRef.current.moved = true;
      }
      cameraRef.current.panX = dragRef.current.origPanX + dx;
      cameraRef.current.panY = dragRef.current.origPanY + dy;
      setHoverInfo(null);
      setHoverDungeon(null);
      return;
    }

    const hit = findSettlementAt(e.clientX, e.clientY);
    hoveredIdRef.current = hit ? hit.s.id : null;
    if (hit) {
      setHoverInfo({ settlement: hit.s, screenX: hit.sx, screenY: hit.sy });
      setHoverDungeon(null);
    } else {
      setHoverInfo(null);
      const dhit = findDungeonAt(e.clientX, e.clientY);
      setHoverDungeon(dhit ? { dungeon: dhit.d, screenX: dhit.sx, screenY: dhit.sy } : null);
    }
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const wasMoved = dragRef.current.moved;
    dragRef.current.active = false;
    if (!wasMoved) {
      const hit = findSettlementAt(e.clientX, e.clientY);
      onSelectSettlement(hit ? hit.s.id : null);
    }
  };

  const handleWheel = (e: React.WheelEvent<HTMLCanvasElement>) => {
    e.preventDefault();
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;

    const prevZoom = cameraRef.current.zoom;
    const factor = e.deltaY < 0 ? 1.14 : 0.88;
    const nextZoom = Math.max(0.75, Math.min(4.5, prevZoom * factor));

    // Anchor zoom smoothly toward pointer position
    const ratio = nextZoom / prevZoom;
    cameraRef.current.panX = mx - rect.width / 2 - (mx - rect.width / 2 - cameraRef.current.panX) * ratio;
    cameraRef.current.panY = my - rect.height / 2 - (my - rect.height / 2 - cameraRef.current.panY) * ratio;
    cameraRef.current.zoom = nextZoom;
    setZoomPct(Math.round(nextZoom * 100));
  };

  const adjustZoom = (factor: number) => {
    const next = Math.max(0.75, Math.min(4.5, cameraRef.current.zoom * factor));
    cameraRef.current.zoom = next;
    setZoomPct(Math.round(next * 100));
  };

  const resetCamera = () => {
    cameraRef.current = { zoom: 1, panX: 0, panY: 0 };
    setZoomPct(100);
  };

  return (
    <div ref={containerRef} className="relative h-full w-full overflow-hidden select-none">
      <canvas
        ref={canvasRef}
        className="block h-full w-full cursor-grab active:cursor-grabbing"
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerLeave={() => {
          dragRef.current.active = false;
          hoveredIdRef.current = null;
          setHoverInfo(null);
        }}
        onWheel={handleWheel}
        aria-label="Interactive 2D historical continent map. Drag to pan, scroll to zoom, click a settlement to inspect."
      />

      {/* Map zoom controls */}
      {!cinemaMode && (
        <div
          className="absolute right-3 bottom-3 flex items-center gap-1 rounded border px-1.5 py-1 text-xs"
          style={{
            backgroundColor: 'var(--bg-panel)',
            borderColor: 'var(--border-subtle)',
            color: 'var(--text-primary)',
          }}
        >
          <button
            type="button"
            onClick={() => adjustZoom(0.82)}
            aria-label="Zoom out map"
            className="h-7 w-7 rounded text-sm font-semibold hover:bg-black/15"
          >
            -
          </button>
          <span className="w-11 text-center tabular-nums text-[11px]" style={{ color: 'var(--text-secondary)' }}>
            {zoomPct}%
          </span>
          <button
            type="button"
            onClick={() => adjustZoom(1.22)}
            aria-label="Zoom in map"
            className="h-7 w-7 rounded text-sm font-semibold hover:bg-black/15"
          >
            +
          </button>
          <button
            type="button"
            onClick={resetCamera}
            className="ml-1 rounded border px-2 py-1 text-[11px] font-medium hover:bg-black/15"
            style={{ borderColor: 'var(--border-subtle)' }}
          >
            Fit
          </button>
        </div>
      )}

      {/* Hover Tooltip */}
      {hoverInfo && !cinemaMode && (
        <div
          className="pointer-events-none absolute z-20 w-52 rounded border px-3 py-2 text-xs shadow-lg"
          style={{
            left: Math.min(
              (containerRef.current?.clientWidth ?? 600) - 220,
              Math.max(12, hoverInfo.screenX + 14),
            ),
            top: Math.max(12, hoverInfo.screenY - 64),
            backgroundColor: 'var(--bg-elevated)',
            borderColor: 'var(--border-strong)',
            color: 'var(--text-primary)',
          }}
        >
          <div className="flex items-baseline justify-between gap-2">
            <span className="font-semibold">{hoverInfo.settlement.name}</span>
            <span className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
              {hoverInfo.settlement.status === 'active'
                ? (hoverInfo.settlement.urbanTier ?? 'Active')
                : hoverInfo.settlement.status}
            </span>
          </div>
          <div className="mt-1 space-y-0.5 text-[11px]" style={{ color: 'var(--text-secondary)' }}>
            <div>
              Pop: <strong className="tabular-nums" style={{ color: 'var(--text-primary)' }}>{hoverInfo.settlement.population.toLocaleString()}</strong>
              {' · '}Tech {hoverInfo.settlement.tech.toFixed(1)}
            </div>
            <div>
              House <strong style={{ color: 'var(--text-primary)' }}>{hoverInfo.settlement.house}</strong> ({hoverInfo.settlement.ruler})
            </div>
            <div>
              {hoverInfo.settlement.race ? `${hoverInfo.settlement.race} · ` : ''}
              {hoverInfo.settlement.biome}
              {hoverInfo.settlement.shielded ? ' · Dragonbond Shield' : hoverInfo.settlement.danger ? ' · Danger Zone' : ''}
            </div>
            {hoverInfo.settlement.isApocalypticCult ? (
              <div className="font-semibold" style={{ color: theme === 'dark' ? '#fda4af' : '#be123c' }}>
                Cult: {hoverInfo.settlement.apocalypticCultName ?? 'Apocalyptic Cult'}
              </div>
            ) : hoverInfo.settlement.dominantFaithId ? (
              <div>
                Faith:{' '}
                <strong style={{ color: 'var(--text-primary)' }}>
                  {hoverInfo.settlement.dominantFaithId}
                </strong>
                {hoverInfo.settlement.faithSect ? ` (${hoverInfo.settlement.faithSect})` : ''}
              </div>
            ) : null}
          </div>
        </div>
      )}

      {/* Living Dungeon Hover Tooltip */}
      {hoverDungeon && !hoverInfo && !cinemaMode && (
        <div
          className="pointer-events-none absolute z-20 w-56 rounded border px-3 py-2 text-xs shadow-lg"
          style={{
            left: Math.min(
              (containerRef.current?.clientWidth ?? 600) - 236,
              Math.max(12, hoverDungeon.screenX + 14),
            ),
            top: Math.max(12, hoverDungeon.screenY - 68),
            backgroundColor: 'var(--bg-elevated)',
            borderColor: 'var(--border-strong)',
            color: 'var(--text-primary)',
          }}
        >
          <div className="flex items-baseline justify-between gap-2">
            <span className="font-semibold">{hoverDungeon.dungeon.name}</span>
            <span className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
              {hoverDungeon.dungeon.status}
            </span>
          </div>
          <div className="mt-1 space-y-0.5 text-[11px]" style={{ color: 'var(--text-secondary)' }}>
            {hoverDungeon.dungeon.isPrimordial && (
              <div className="font-semibold" style={{ color: theme === 'dark' ? '#fde047' : '#a16207' }}>
                Pre-Timeline Ruin · {hoverDungeon.dungeon.ancientCivName ?? 'Extinct Empire'}
              </div>
            )}
            <div>
              Origin: <strong style={{ color: 'var(--text-primary)' }}>{hoverDungeon.dungeon.originRace}</strong> · Fallen Yr {hoverDungeon.dungeon.createdYear.toLocaleString()}
            </div>
            <div>
              Layers: <strong style={{ color: 'var(--text-primary)' }}>{hoverDungeon.dungeon.layersExplored}/{hoverDungeon.dungeon.maxLayers}</strong>
              {' · '}Tier {hoverDungeon.dungeon.dangerTier} · Tech Vaults: {hoverDungeon.dungeon.buriedTechsCount}
            </div>
            {hoverDungeon.dungeon.sealedThreat && !hoverDungeon.dungeon.sealedThreatAwakened && (
              <div className="font-semibold" style={{ color: theme === 'dark' ? '#f0abfc' : '#7e22ce' }}>
                Ancient Seal: {hoverDungeon.dungeon.sealedThreat.replace(/_/g, ' ')}
              </div>
            )}
            {hoverDungeon.dungeon.sealedThreatAwakened && (
              <div className="font-semibold" style={{ color: theme === 'dark' ? '#fca5a5' : '#b91c1c' }}>
                Seal Breached! Threat Awakened
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
});
