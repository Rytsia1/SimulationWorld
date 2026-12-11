import { memo, useEffect, useRef, useState } from 'react';
import { getInterpolatedSnapshot, getRecentEventsInWindow } from '../data/timelineIndex';
import {
  getCategoryColor,
  type EventCategory,
  type LivingDungeonFrame,
  type NotableInfo,
  type SettlementFrame,
  type SimulationDataset,
  type ThemeMode,
} from '../data/types';
import { BASEMAP_PAD, buildBasemap, drawBackdrop, drawVignette, type Basemap } from '../map/basemap';
import {
  DEFAULT_MAP_SIZE,
  NO_INSETS,
  capitalIds,
  getTransform,
  maxZoomForMap,
  settlementTier,
  sx,
  sy,
  zoomAt,
  type Insets,
} from '../map/geometry';
import { placeLabels } from '../map/labels';
import {
  DEFAULT_LAYERS,
  drawAmbient,
  drawArcane,
  drawArcaneSky,
  drawDiplomacy,
  drawDungeons,
  drawGreatWonders,
  drawInstitutionsAndRuins,
  drawJourneys,
  drawLineage,
  drawMigrations,
  drawNotables,
  drawParties,
  drawPirateHavens,
  drawPulses,
  drawQuests,
  drawSeaLanes,
  drawSettlements,
  drawSupernaturalAfflictions,
  drawTerrainScarsAndLandmarks,
  drawTrade,
  drawWorldCouncils,
  notableBadges,
  settlementMarkRadius,
  queueAreaLabels,
  type MapLayers,
  type MapMode,
  type PulseRing,
  type Scene,
} from '../map/overlays';
import { computeTerritory, territoryKey, type Territory } from '../map/territory';
import { atlasPalette } from '../map/theme';
import { MapHud, type MapSearchResult, type RealmSwatch } from './MapHud';

interface WorldMapCanvasProps {
  dataset: SimulationDataset;
  currentYear: number;
  theme: ThemeMode;
  selectedHouse: string | null;
  selectedSettlementId: number | null;
  activeCategories: Set<EventCategory>;
  minImpact: number;
  cinemaMode: boolean;
  /** Screen area covered by drawers and bars; the map fits into the rest. */
  insets?: Insets;
  /** Where HUD controls sit; defaults to `insets` (a drawer can push the HUD without refitting the map). */
  hudInsets?: Insets;
  onSelectSettlement: (id: number | null) => void;
  /** Opens the character sheet for a notable person's badge. */
  onOpenNotable?: (id: number) => void;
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

/** Events that leave a site burning on the ambient layer for a few years. */
const FIRE_EVENTS = new Set(['MAJOR_BATTLE', 'CITY_SACKED', 'DRAGON_MIGRATION_BURN']);

const mapSize = (ds: SimulationDataset) => ({
  W: ds.metadata.biomeGrid?.width ?? (ds.metadata.width || DEFAULT_MAP_SIZE),
  H: ds.metadata.biomeGrid?.height ?? (ds.metadata.height || DEFAULT_MAP_SIZE),
});

export const WorldMapCanvas = memo(function WorldMapCanvas({
  dataset,
  currentYear,
  theme,
  selectedHouse,
  selectedSettlementId,
  activeCategories,
  minImpact,
  cinemaMode,
  insets = NO_INSETS,
  hudInsets = insets,
  onSelectSettlement,
  onOpenNotable,
}: WorldMapCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [hoverInfo, setHoverInfo] = useState<HoverInfo | null>(null);
  const [hoverDungeon, setHoverDungeon] = useState<HoverDungeonInfo | null>(null);
  const [hoverNotable, setHoverNotable] = useState<{ n: NotableInfo; x: number; y: number } | null>(null);
  const [zoomPct, setZoomPct] = useState(100);
  const [mode, setMode] = useState<MapMode>('terrain');
  const [layers, setLayers] = useState<MapLayers>(DEFAULT_LAYERS);
  const [realms, setRealms] = useState<RealmSwatch[]>([]);

  // Mutable camera / animation state: the render loop reads refs, so React never re-renders per frame.
  const cameraRef = useRef({ zoom: 1, panX: 0, panY: 0 });
  const dragRef = useRef({ active: false, moved: false, startX: 0, startY: 0, origPanX: 0, origPanY: 0 });
  const pulsesRef = useRef<PulseRing[]>([]);
  const firesRef = useRef<Array<{ x: number; y: number; age: number }>>([]);
  const seenPulseIdsRef = useRef<Set<string>>(new Set());
  const lastYearRef = useRef<number>(currentYear);
  const hoveredIdRef = useRef<number | null>(null);
  const basemapRef = useRef<{ ds: SimulationDataset; theme: ThemeMode; map: Basemap } | null>(null);
  const territoryRef = useRef<Territory | null>(null);

  const propsRef = useRef({ dataset, currentYear, theme, selectedHouse, selectedSettlementId, insets, mode, layers });
  propsRef.current = { dataset, currentYear, theme, selectedHouse, selectedSettlementId, insets, mode, layers };

  useEffect(() => {
    pulsesRef.current = [];
    seenPulseIdsRef.current.clear();
    territoryRef.current = null;
    cameraRef.current = { zoom: 1, panX: 0, panY: 0 };
    setZoomPct(100);
  }, [dataset]);

  // Ambient fires: battles, sacks and dragon burns from the last four years keep burning on the map.
  useEffect(() => {
    firesRef.current = getRecentEventsInWindow(dataset.events, currentYear, 4, 0)
      .filter((e) => FIRE_EVENTS.has(e.eventType) && e.x !== undefined && e.y !== undefined)
      .slice(0, 24)
      .map((e) => ({ x: e.x as number, y: e.y as number, age: Math.max(0, currentYear - e.year) }));
  }, [dataset, currentYear]);

  // Spawn pulse rings when the timeline crosses notable events.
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
    if (pulsesRef.current.length > 24) pulsesRef.current = pulsesRef.current.slice(-24);
    if (seenPulseIdsRef.current.size > 600) seenPulseIdsRef.current.clear();
  }, [currentYear, dataset, theme, selectedHouse, activeCategories, minImpact]);

  const viewTransform = () => {
    const container = containerRef.current;
    const { W, H } = mapSize(propsRef.current.dataset);
    const w = container?.clientWidth ?? 800;
    const h = container?.clientHeight ?? 600;
    return getTransform(w, h, W, H, cameraRef.current, propsRef.current.insets);
  };

  // Render loop.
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
      // Schedule first so one bad frame can never stop the loop.
      rafId = requestAnimationFrame(draw);
      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const P = propsRef.current;
      const ds = P.dataset;
      const { W, H } = mapSize(ds);
      const meta = ds.metadata;

      let bm = basemapRef.current;
      if (!bm || bm.ds !== ds || bm.theme !== P.theme) {
        bm = {
          ds,
          theme: P.theme,
          map: buildBasemap({ grid: meta.biomeGrid, width: W, height: H, dangerCorridorX: meta.dangerCorridorX, seed: meta.seed }, P.theme),
        };
        basemapRef.current = bm;
        territoryRef.current = null;
      }

      const t = getTransform(width, height, W, H, cameraRef.current, P.insets);
      drawBackdrop(ctx, width, height, P.theme);
      // Pixel-art terrain: hard pixels when magnified, smoothed only when shrunk below one device px per art px.
      ctx.imageSmoothingEnabled = t.scale * dpr < bm.map.ppt;
      ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(
        bm.map.canvas,
        t.ox - BASEMAP_PAD * t.scale,
        t.oy - BASEMAP_PAD * t.scale,
        (W + BASEMAP_PAD * 2) * t.scale,
        (H + BASEMAP_PAD * 2) * t.scale,
      );

      const frame = getInterpolatedSnapshot(ds.snapshots, P.currentYear);
      const scene: Scene = {
        ctx,
        t,
        pal: atlasPalette(P.theme),
        theme: P.theme,
        frame,
        meta,
        year: P.currentYear,
        now,
        reducedMotion,
        selId: P.selectedSettlementId,
        hoverId: hoveredIdRef.current,
        selHouse: P.selectedHouse,
        mode: P.mode,
        layers: P.layers,
        labels: [],
        obstacles: [],
        ambient: P.layers.atmosphere
          ? {
              ppt: bm.map.ppt,
              width: W,
              height: H,
              pad: BASEMAP_PAD,
              seed: meta.seed | 0,
              volcanoes: bm.map.volcanoes,
              coast: bm.map.coast,
              fires: firesRef.current,
            }
          : undefined,
      };

      // Realms: political mode shows them fully, trade and diplomacy faintly underneath.
      let realmList: Territory['realms'] = [];
      if (P.mode !== 'terrain') {
        const key = territoryKey(frame.settlements, P.theme);
        if (territoryRef.current?.key !== key) {
          territoryRef.current = computeTerritory(meta.biomeGrid, W, H, frame.settlements, bm.map.landMask, P.theme);
          const next = territoryRef.current.realms.filter((r) => r.tiles > 0).sort((a, b) => b.tiles - a.tiles);
          setRealms(next.map((r) => ({ name: r.name, color: r.color })));
        }
        const terr = territoryRef.current;
        realmList = terr.realms;
        ctx.save();
        ctx.globalAlpha = P.mode === 'political' ? 0.34 : 0.13;
        ctx.imageSmoothingEnabled = true; // realm fills are soft-edged by design, unlike the pixel terrain
        ctx.drawImage(terr.fill, t.ox, t.oy, W * t.scale, H * t.scale);
        ctx.restore();
        if (P.mode === 'political') {
          ctx.save();
          ctx.lineCap = 'round';
          for (const r of terr.realms) {
            ctx.beginPath();
            for (let i = 0; i < r.segs.length; i += 4) {
              ctx.moveTo(sx(t, r.segs[i]), sy(t, r.segs[i + 1]));
              ctx.lineTo(sx(t, r.segs[i + 2]), sy(t, r.segs[i + 3]));
            }
            ctx.strokeStyle = scene.pal.halo;
            ctx.lineWidth = 3.2;
            ctx.stroke();
            ctx.strokeStyle = r.color;
            ctx.lineWidth = 1.5;
            ctx.stroke();
          }
          ctx.restore();
        }
      }

      drawAmbient(scene, 'ground');
      drawTerrainScarsAndLandmarks(scene);
      if (P.mode === 'terrain') {
        if (P.layers.arcane) drawArcane(scene);
        if (P.layers.dungeons) drawDungeons(scene);
        if (P.layers.institutions) drawInstitutionsAndRuins(scene);
        if (P.layers.dungeons || P.layers.ships) drawPirateHavens(scene);
      } else if (P.mode === 'trade') {
        if (P.layers.lanes) drawSeaLanes(scene);
        drawTrade(scene);
        drawPirateHavens(scene);
        if (P.layers.migrations) drawMigrations(scene);
      } else if (P.mode === 'diplomacy') {
        drawDiplomacy(scene);
      }
      drawLineage(scene);
      drawSettlements(scene);
      if (P.mode === 'terrain' && P.layers.arcane) drawArcaneSky(scene);
      drawGreatWonders(scene);
      if (P.mode === 'terrain' || P.mode === 'political') drawSupernaturalAfflictions(scene);
      if (P.mode === 'diplomacy' || P.mode === 'political') drawWorldCouncils(scene);
      drawAmbient(scene, 'fire');
      if (P.layers.notables) drawNotables(scene);
      if (P.mode === 'trade' && P.layers.ships) drawJourneys(scene, false);
      if (P.mode === 'diplomacy') drawJourneys(scene, true);
      if (P.mode === 'terrain' && P.layers.adventurers) {
        drawQuests(scene);
        drawParties(scene);
      }
      drawAmbient(scene, 'air');
      queueAreaLabels(scene, P.mode === 'political' ? realmList : []);
      placeLabels(ctx, scene.labels, scene.obstacles, width, height);
      pulsesRef.current = drawPulses(scene, pulsesRef.current);
      drawVignette(ctx, width, height, P.theme);
    };
    rafId = requestAnimationFrame(draw);

    // Native wheel listener: React's is passive, so it cannot stop the page from scrolling.
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const rect = canvas.getBoundingClientRect();
      const ins = propsRef.current.insets;
      const { W, H } = mapSize(propsRef.current.dataset);
      const cx = ins.left + (rect.width - ins.left - ins.right) / 2;
      const cy = ins.top + (rect.height - ins.top - ins.bottom) / 2;
      zoomAt(
        cameraRef.current,
        e.deltaY < 0 ? 1.14 : 1 / 1.14,
        e.clientX - rect.left,
        e.clientY - rect.top,
        cx,
        cy,
        maxZoomForMap(W, H),
      );
      setZoomPct(Math.round(cameraRef.current.zoom * 100));
    };
    canvas.addEventListener('wheel', onWheel, { passive: false });

    return () => {
      cancelAnimationFrame(rafId);
      ro.disconnect();
      canvas.removeEventListener('wheel', onWheel);
    };
  }, []);

  const localPoint = (clientX: number, clientY: number) => {
    const rect = canvasRef.current!.getBoundingClientRect();
    return [clientX - rect.left, clientY - rect.top] as const;
  };

  // Hit-testing shares the drawing transform and symbol radii.
  const findSettlementAt = (clientX: number, clientY: number): HoverInfo | null => {
    if (!canvasRef.current) return null;
    const [px, py] = localPoint(clientX, clientY);
    const t = viewTransform();
    const frame = getInterpolatedSnapshot(dataset.snapshots, currentYear);
    const caps = capitalIds(frame.settlements);
    let best: (HoverInfo & { d: number }) | null = null;
    for (const s of frame.settlements) {
      const x = sx(t, s.x);
      const y = sy(t, s.y);
      const d = Math.hypot(px - x, py - y);
      const reach = Math.max(8, settlementMarkRadius(settlementTier(s, caps.has(s.id)), t) + 4);
      if (d <= reach && (!best || d < best.d)) best = { settlement: s, screenX: x, screenY: y, d };
    }
    return best;
  };

  const findNotableAt = (clientX: number, clientY: number) => {
    if (!canvasRef.current || !layers.notables) return null;
    const [px, py] = localPoint(clientX, clientY);
    const frame = getInterpolatedSnapshot(dataset.snapshots, currentYear);
    let best: { n: NotableInfo; x: number; y: number; d: number } | null = null;
    for (const b of notableBadges(viewTransform(), frame, dataset.metadata.notables ?? [], currentYear)) {
      const d = Math.hypot(px - b.x, py - b.y);
      if (d <= 8 && (!best || d < best.d)) best = { n: b.n, x: b.x, y: b.y, d };
    }
    return best;
  };

  const findDungeonAt = (clientX: number, clientY: number): HoverDungeonInfo | null => {
    if (!canvasRef.current || mode !== 'terrain' || !layers.dungeons) return null;
    const [px, py] = localPoint(clientX, clientY);
    const t = viewTransform();
    const frame = getInterpolatedSnapshot(dataset.snapshots, currentYear);
    let best: (HoverDungeonInfo & { d: number }) | null = null;
    for (const dg of frame.livingDungeons ?? []) {
      const x = sx(t, dg.x);
      const y = sy(t, dg.y);
      const d = Math.hypot(px - x, py - y);
      if (d <= 9 && (!best || d < best.d)) best = { dungeon: dg, screenX: x, screenY: y, d };
    }
    return best;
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
      if (Math.hypot(dx, dy) > 4) dragRef.current.moved = true;
      cameraRef.current.panX = dragRef.current.origPanX + dx;
      cameraRef.current.panY = dragRef.current.origPanY + dy;
      setHoverInfo(null);
      setHoverDungeon(null);
      return;
    }
    const person = findNotableAt(e.clientX, e.clientY);
    setHoverNotable(person);
    const hit = person ? null : findSettlementAt(e.clientX, e.clientY);
    hoveredIdRef.current = hit ? hit.settlement.id : null;
    setHoverInfo(hit);
    setHoverDungeon(hit || person ? null : findDungeonAt(e.clientX, e.clientY));
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const wasMoved = dragRef.current.moved;
    dragRef.current.active = false;
    if (wasMoved) return;
    const person = findNotableAt(e.clientX, e.clientY);
    if (person && onOpenNotable) onOpenNotable(person.n.id);
    else onSelectSettlement(findSettlementAt(e.clientX, e.clientY)?.settlement.id ?? null);
  };

  const zoomBy = (factor: number) => {
    const c = containerRef.current;
    if (!c) return;
    const { W, H } = mapSize(dataset);
    const cx = insets.left + (c.clientWidth - insets.left - insets.right) / 2;
    const cy = insets.top + (c.clientHeight - insets.top - insets.bottom) / 2;
    zoomAt(cameraRef.current, factor, cx, cy, cx, cy, maxZoomForMap(W, H));
    setZoomPct(Math.round(cameraRef.current.zoom * 100));
  };

  const resetCamera = () => {
    cameraRef.current = { zoom: 1, panX: 0, panY: 0 };
    setZoomPct(100);
  };

  const focusMapLocation = (item: MapSearchResult) => {
    const c = containerRef.current;
    if (c) {
      const { W, H } = mapSize(dataset);
      const maxZ = maxZoomForMap(W, H);
      const targetZoom = Math.min(maxZ, Math.max(cameraRef.current.zoom, 2.4 * Math.max(1, Math.max(W, H) / 60)));
      const baseT = getTransform(c.clientWidth, c.clientHeight, W, H, { zoom: targetZoom, panX: 0, panY: 0 }, insets);
      const areaW = Math.max(120, c.clientWidth - insets.left - insets.right);
      const areaH = Math.max(120, c.clientHeight - insets.top - insets.bottom);
      const cx = insets.left + areaW / 2;
      const cy = insets.top + areaH / 2;
      cameraRef.current = {
        zoom: targetZoom,
        panX: cx - sx(baseT, item.x),
        panY: cy - sy(baseT, item.y),
      };
      setZoomPct(Math.round(targetZoom * 100));
    }
    if (item.settlementId !== undefined) {
      onSelectSettlement(item.settlementId);
    } else if (item.notableId !== undefined && onOpenNotable) {
      onOpenNotable(item.notableId);
    }
  };

  const frameNow = getInterpolatedSnapshot(dataset.snapshots, currentYear);
  const searchItems: MapSearchResult[] = [
    ...frameNow.settlements
      .filter((s) => s.status === 'active')
      .map((s) => ({
        id: `city-${s.id}`,
        label: s.name,
        sublabel: `${s.faction ?? `House ${s.house}`} · ${Math.round(s.population).toLocaleString()}`,
        kind: 'settlement' as const,
        x: s.x,
        y: s.y,
        settlementId: s.id,
      })),
    ...(dataset.metadata.ancientSettlements ?? []).map((r) => ({
      id: `ruin-${r.id}`,
      label: r.name,
      sublabel: `Ancient Ruin · ${r.ruinType}`,
      kind: 'ruin' as const,
      x: r.x,
      y: r.y,
    })),
  ];
  const weave = frameNow.weaveStability ?? 100;
  const tooltipLeft = (x: number, w: number) => Math.min((containerRef.current?.clientWidth ?? 600) - w - 12, Math.max(12, x + 14));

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
          setHoverDungeon(null);
        }}
        aria-label="World atlas. Drag to pan, scroll to zoom, click a settlement to inspect it."
      />

      {!cinemaMode && (
        <MapHud
          mode={mode}
          layers={layers}
          theme={theme}
          insets={hudInsets}
          zoomPct={zoomPct}
          realms={realms}
          searchItems={searchItems}
          onMode={setMode}
          onLayers={setLayers}
          onZoom={zoomBy}
          onFit={resetCamera}
          onSelectSearchResult={focusMapLocation}
        />
      )}

      {!cinemaMode && (frameNow.spellplagueActive || weave < 85) && (
        <div
          className="hud-glass pointer-events-none absolute left-1/2 z-10 -translate-x-1/2 rounded-full px-3 py-1 text-[11px] font-semibold tabular-nums"
          style={{ top: insets.top + 58, color: frameNow.spellplagueActive ? 'var(--accent-teal)' : 'var(--text-secondary)' }}
        >
          {frameNow.spellplagueActive ? `Spellplague · Weave ${Math.round(weave)}%` : `Weave stability ${Math.round(weave)}%`}
        </div>
      )}

      {hoverInfo && !cinemaMode && (
        <div
          className="hud-glass pointer-events-none absolute z-20 w-52 rounded-lg px-3 py-2 text-xs"
          style={{ left: tooltipLeft(hoverInfo.screenX, 208), top: Math.max(12, hoverInfo.screenY - 64) }}
        >
          <div className="flex items-baseline justify-between gap-2">
            <span className="font-semibold">{hoverInfo.settlement.name}</span>
            <span className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
              {hoverInfo.settlement.status === 'active' ? (hoverInfo.settlement.urbanTier ?? 'Active') : hoverInfo.settlement.status}
            </span>
          </div>
          <div className="mt-1 space-y-0.5 text-[11px]" style={{ color: 'var(--text-secondary)' }}>
            {hoverInfo.settlement.faction && (
              <div>
                Realm <strong style={{ color: 'var(--text-primary)' }}>{hoverInfo.settlement.faction}</strong>
              </div>
            )}
            <div>
              Pop:{' '}
              <strong className="tabular-nums" style={{ color: 'var(--text-primary)' }}>
                {hoverInfo.settlement.population.toLocaleString()}
              </strong>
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
                Faith: <strong style={{ color: 'var(--text-primary)' }}>{hoverInfo.settlement.dominantFaithId}</strong>
                {hoverInfo.settlement.faithSect ? ` (${hoverInfo.settlement.faithSect})` : ''}
              </div>
            ) : null}
          </div>
        </div>
      )}

      {hoverNotable && !cinemaMode && (
        <div
          className="hud-glass pointer-events-none absolute z-20 w-52 rounded-lg px-3 py-2 text-xs"
          style={{ left: tooltipLeft(hoverNotable.x, 208), top: Math.max(12, hoverNotable.y - 62) }}
        >
          <div className="font-semibold">{hoverNotable.n.name}</div>
          <div className="mt-0.5 text-[11px]" style={{ color: 'var(--text-secondary)' }}>
            {hoverNotable.n.title}
          </div>
          <div className="mt-0.5 text-[11px] font-medium" style={{ color: 'var(--accent-gold)' }}>
            Lv {hoverNotable.n.level} {hoverNotable.n.cls}
            {hoverNotable.n.subclass ? ` · ${hoverNotable.n.subclass}` : ''}
          </div>
          <div className="mt-0.5 text-[10px]" style={{ color: 'var(--text-muted)' }}>
            Click for character sheet
          </div>
        </div>
      )}

      {hoverDungeon && !hoverInfo && !cinemaMode && (
        <div
          className="hud-glass pointer-events-none absolute z-20 w-56 rounded-lg px-3 py-2 text-xs"
          style={{ left: tooltipLeft(hoverDungeon.screenX, 224), top: Math.max(12, hoverDungeon.screenY - 68) }}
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
              Origin: <strong style={{ color: 'var(--text-primary)' }}>{hoverDungeon.dungeon.originRace}</strong> · Fallen Yr{' '}
              {hoverDungeon.dungeon.createdYear.toLocaleString()}
            </div>
            <div>
              Layers:{' '}
              <strong style={{ color: 'var(--text-primary)' }}>
                {hoverDungeon.dungeon.layersExplored}/{hoverDungeon.dungeon.maxLayers}
              </strong>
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
