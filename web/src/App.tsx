import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ChroniclePanel } from './components/ChroniclePanel';
import { CharacterSheet } from './components/CharacterSheet';
import { NotablesDrawer } from './components/NotablesDrawer';
import { OverviewDrawer } from './components/OverviewDrawer';
import {
  CinemaIcon,
  CloseIcon,
  CompassIcon,
  PauseIcon,
  PlayIcon,
  ThemeScrollIcon,
  UploadAtlasIcon,
} from './components/Icons';
import { ImportModal } from './components/ImportModal';
import { LiveControlBar, type NewLiveWorldParams } from './components/LiveControlBar';
import { PopulationChart } from './components/PopulationChart';
import { SettlementInspector } from './components/SettlementInspector';
import { PLAYBACK_SPEEDS, TimelineScrubber, type PlaybackSpeed } from './components/TimelineScrubber';
import { WorldCreatorModal } from './components/WorldCreatorModal';
import { WorldMapCanvas } from './components/WorldMapCanvas';
import type { Insets } from './map/geometry';
import { parseJsonOrJsonl } from './data/jsonLoader';
import { generateMockDataset } from './data/mockGenerator';
import { loadSqliteDatabase } from './data/sqlLoader';
import { getInterpolatedSnapshot, getRecentEventsInWindow } from './data/timelineIndex';
import {
  ALL_EVENT_CATEGORIES,
  getCategoryColor,
  type EventCategory,
  type HistoryEvent,
  type SimulationDataset,
  type ThemeMode,
} from './data/types';
import { useAnimationController } from './hooks/useAnimationController';
import { useLiveSimulation } from './hooks/useLiveSimulation';
import { BUFFER_STATUS_META } from './live/animationState';

/** Live pixel height of an element (0 when unmounted). */
function useHeight<T extends HTMLElement>(): [(el: T | null) => void, number] {
  const [h, setH] = useState(0);
  const ro = useRef<ResizeObserver | null>(null);
  const ref = useCallback((el: T | null) => {
    ro.current?.disconnect();
    if (!el) {
      setH(0);
      return;
    }
    ro.current = new ResizeObserver(() => setH(el.offsetHeight));
    ro.current.observe(el);
    setH(el.offsetHeight);
  }, []);
  return [ref, h];
}

function useMediaQuery(query: string): boolean {
  const [match, setMatch] = useState(() => window.matchMedia(query).matches);
  useEffect(() => {
    const mq = window.matchMedia(query);
    const on = () => setMatch(mq.matches);
    mq.addEventListener('change', on);
    return () => mq.removeEventListener('change', on);
  }, [query]);
  return match;
}

const CHRONICLE_W = 384;
const INSPECTOR_W = 344;
const OVERVIEW_W = 520;
const OVERVIEW_REFRESH_YEARS = 25;

export function App() {
  const [staticDataset, setStaticDataset] = useState<SimulationDataset>(() =>
    generateMockDataset(1042, 1000),
  );
  const [livePanelOpen, setLivePanelOpen] = useState<boolean>(false);
  const [theme, setTheme] = useState<ThemeMode>('dark');
  const [cinemaMode, setCinemaMode] = useState<boolean>(false);
  const [chronicleOpen, setChronicleOpen] = useState<boolean>(() => window.innerWidth >= 1280);
  const [statsOpen, setStatsOpen] = useState<boolean>(false);
  const [notablesOpen, setNotablesOpen] = useState<boolean>(false);
  const [overviewOpen, setOverviewOpen] = useState<boolean>(false);
  const [sheetId, setSheetId] = useState<number | null>(null);
  const wide = useMediaQuery('(min-width: 1024px)');
  const [topRef, topH] = useHeight<HTMLDivElement>();
  const [bottomRef, bottomH] = useHeight<HTMLDivElement>();

  // Live backend simulation hook (WebSocket + incremental WorldUpdateBuffer)
  const live = useLiveSimulation();
  const isLiveActive = live.sessionId !== null && live.liveDataset !== null;
  const dataset = isLiveActive && live.liveDataset ? live.liveDataset : staticDataset;
  const maxYear = isLiveActive
    ? Math.max(1, live.simulationYear)
    : Math.max(1, staticDataset.metadata.years);

  // Decoupled frontend animation controller (displayYear <= simulationYear)
  const anim = useAnimationController({
    maxYear,
    isLiveMode: isLiveActive,
    connectionState: live.connectionState,
    initialYear: 180,
    initialSpeed: 4,
  });
  const currentYear = anim.displayYear;
  const playing = anim.playing;
  const speed = anim.speed;

  // Keep live buffer retention anchor aligned with current displayYear
  useEffect(() => {
    live.setDisplayYearHint(currentYear);
  }, [live, currentYear]);

  // Unified Sync handlers: one Play/Pause, Speed, Step, and Scrub controls both simulation & animation
  const handleTogglePlay = useCallback(() => {
    if (playing) {
      anim.pause();
      if (isLiveActive) {
        void live.pauseBackend();
      }
      return;
    }
    if (isLiveActive) {
      const atFrontier = currentYear >= maxYear - 1.5;
      if (atFrontier) {
        anim.jumpToLive();
        void live.setBackendSpeed(speed).then(() => live.resumeBackend());
      } else {
        // Replay saved history smoothly; backend stays paused until reaching live frontier
        anim.play();
      }
    } else {
      anim.togglePlay();
    }
  }, [playing, isLiveActive, currentYear, maxYear, speed, anim, live]);

  const handleChangeSpeed = useCallback(
    (nextSpeed: PlaybackSpeed) => {
      anim.setSpeed(nextSpeed);
      if (isLiveActive) {
        void live.setBackendSpeed(nextSpeed);
      }
    },
    [anim, isLiveActive, live],
  );

  const handleCycleSpeed = useCallback(() => {
    const idx = PLAYBACK_SPEEDS.indexOf(speed);
    const nextSpeed = PLAYBACK_SPEEDS[(idx + 1) % PLAYBACK_SPEEDS.length];
    handleChangeSpeed(nextSpeed);
  }, [speed, handleChangeSpeed]);

  const handleStepYear = useCallback(async () => {
    anim.pause();
    if (isLiveActive && currentYear >= maxYear - 1.5) {
      if (live.runtimeStatus?.state === 'RUNNING') {
        await live.pauseBackend();
      }
      const nextYr = await live.stepBackend();
      if (nextYr !== null) {
        anim.seekTo(nextYr);
      }
    } else {
      anim.seekTo(Math.min(maxYear, Math.floor(currentYear) + 1));
    }
  }, [anim, isLiveActive, currentYear, maxYear, live]);

  const handleFollowLive = useCallback(() => {
    anim.jumpToLive();
    if (isLiveActive) {
      void live.setBackendSpeed(speed).then(() => live.resumeBackend());
    }
  }, [anim, isLiveActive, speed, live]);

  // Auto-resume backend seamlessly when history replay reaches the live frontier
  const prevFollowLiveRef = useRef<boolean>(false);
  useEffect(() => {
    const justReachedLive = anim.followLive && !prevFollowLiveRef.current;
    prevFollowLiveRef.current = anim.followLive;
    if (
      justReachedLive &&
      isLiveActive &&
      playing &&
      live.runtimeStatus?.state === 'PAUSED'
    ) {
      void live.setBackendSpeed(speed).then(() => live.resumeBackend());
    }
  }, [anim.followLive, isLiveActive, playing, live, speed]);

  // Story & inspection filters
  const [activeCategories, setActiveCategories] = useState<Set<EventCategory>>(
    () => new Set(ALL_EVENT_CATEGORIES),
  );
  const [minImpact, setMinImpact] = useState<number>(6);
  const [selectedHouse, setSelectedHouse] = useState<string | null>(null);
  const [selectedSettlementId, setSelectedSettlementId] = useState<number | null>(null);

  // Import state
  const [importOpen, setImportOpen] = useState<boolean>(false);
  const [worldCreatorOpen, setWorldCreatorOpen] = useState<boolean>(false);
  const [loadingFile, setLoadingFile] = useState<string | null>(null);
  const [importError, setImportError] = useState<string | null>(null);
  const [windowDragOver, setWindowDragOver] = useState<boolean>(false);

  // Sync theme attribute on document root
  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
  }, [theme]);

  const currentFrame = useMemo(
    () => getInterpolatedSnapshot(dataset.snapshots, currentYear),
    [dataset.snapshots, currentYear],
  );

  const selectedSettlement = useMemo(() => {
    if (selectedSettlementId === null) return null;
    return currentFrame.settlements.find((s) => s.id === selectedSettlementId) ?? null;
  }, [currentFrame.settlements, selectedSettlementId]);

  // Cinema Mode headline banner for impact >= 8 events near current playhead
  const cinemaHeadline = useMemo(() => {
    if (!cinemaMode) return null;
    const recent = getRecentEventsInWindow(dataset.events, currentYear, 14, 8);
    if (selectedHouse) {
      return recent.find((e) => e.houseHint === selectedHouse) ?? recent[0] ?? null;
    }
    return recent[0] ?? null;
  }, [cinemaMode, dataset.events, currentYear, selectedHouse]);

  const filteredMajorEvents = useMemo(() => {
    return dataset.majorEvents.filter((ev) => {
      if (!activeCategories.has(ev.category)) return false;
      if (selectedHouse && ev.houseHint !== selectedHouse) return false;
      return true;
    });
  }, [dataset.majorEvents, activeCategories, selectedHouse]);

  const jumpNextMajor = useCallback(() => {
    const pool = filteredMajorEvents.length > 0 ? filteredMajorEvents : dataset.majorEvents;
    const next = pool.find((ev) => ev.year > Math.floor(currentYear));
    if (next) {
      anim.pause();
      anim.seekTo(next.year);
      if (isLiveActive && live.runtimeStatus?.state === 'RUNNING') {
        void live.pauseBackend();
      }
      if (next.settlementId !== null) setSelectedSettlementId(next.settlementId);
    }
  }, [filteredMajorEvents, dataset.majorEvents, currentYear, anim, isLiveActive, live]);

  const jumpPrevMajor = useCallback(() => {
    const pool = filteredMajorEvents.length > 0 ? filteredMajorEvents : dataset.majorEvents;
    for (let i = pool.length - 1; i >= 0; i--) {
      if (pool[i].year < Math.ceil(currentYear)) {
        anim.pause();
        anim.seekTo(pool[i].year);
        if (isLiveActive && live.runtimeStatus?.state === 'RUNNING') {
          void live.pauseBackend();
        }
        if (pool[i].settlementId !== null) setSelectedSettlementId(pool[i].settlementId);
        return;
      }
    }
  }, [filteredMajorEvents, dataset.majorEvents, currentYear, anim, isLiveActive, live]);

  // Keyboard shortcuts: Space (play/pause), [ / ] (prev/next major), C (cinema), Escape (close overlays)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return;

      if (e.code === 'Space') {
        e.preventDefault();
        handleTogglePlay();
      } else if (e.key === ']') {
        e.preventDefault();
        jumpNextMajor();
      } else if (e.key === '[') {
        e.preventDefault();
        jumpPrevMajor();
      } else if (e.key.toLowerCase() === 'c') {
        setCinemaMode((c) => !c);
      } else if (e.key === 'Escape') {
        if (importOpen) setImportOpen(false);
        else if (sheetId !== null) setSheetId(null);
        else if ((chronicleOpen || notablesOpen || overviewOpen) && !wide) {
          setChronicleOpen(false);
          setNotablesOpen(false);
          setOverviewOpen(false);
        }
        else if (selectedSettlementId !== null) setSelectedSettlementId(null);
        else if (cinemaMode) setCinemaMode(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [handleTogglePlay, jumpNextMajor, jumpPrevMajor, importOpen, chronicleOpen, notablesOpen, overviewOpen, sheetId, wide, selectedSettlementId, cinemaMode]);

  const handleImportFile = async (file: File) => {
    setLoadingFile(file.name);
    setImportError(null);
    try {
      const lower = file.name.toLowerCase();
      let loaded: SimulationDataset;
      if (lower.endsWith('.db') || lower.endsWith('.sqlite') || lower.endsWith('.sqlite3')) {
        const buf = await file.arrayBuffer();
        loaded = await loadSqliteDatabase(buf, file.name);
      } else {
        const text = await file.text();
        loaded = parseJsonOrJsonl(text, file.name);
      }
      if (live.sessionId) {
        live.disconnectOnly();
      }
      setStaticDataset(loaded);
      anim.resetToYear(Math.min(180, loaded.metadata.years), false);
      setSelectedHouse(null);
      setSelectedSettlementId(null);
      setImportOpen(false);
    } catch (err) {
      setImportError(err instanceof Error ? err.message : 'Unable to parse the selected file.');
    } finally {
      setLoadingFile(null);
    }
  };

  const handleStartNewLiveWorld = async (params: NewLiveWorldParams) => {
    setSelectedHouse(null);
    setSelectedSettlementId(null);
    const ok = await live.startNewSession({
      seed: params.seed,
      mapWidth: params.mapWidth,
      mapHeight: params.mapHeight,
      geographyProfile: params.geographyProfile,
      targetTicksPerSec: speed,
      autoStart: true,
    });
    if (ok) {
      anim.resetToYear(1, true, true);
    }
  };

  const handleToggleCategory = (cat: EventCategory) => {
    setActiveCategories((prev) => {
      const next = new Set(prev);
      if (next.has(cat)) {
        if (next.size > 1) next.delete(cat);
      } else {
        next.add(cat);
      }
      return next;
    });
  };

  const handleSelectEvent = (ev: HistoryEvent) => {
    anim.pause();
    anim.seekTo(ev.year);
    if (isLiveActive && ev.year < maxYear - 1.5 && live.runtimeStatus?.state === 'RUNNING') {
      void live.pauseBackend();
    }
    if (ev.settlementId !== null) {
      setSelectedSettlementId(ev.settlementId);
    }
    if (!wide) setChronicleOpen(false);
  };

  const handleResetFilters = () => {
    setActiveCategories(new Set(ALL_EVENT_CATEGORIES));
    setMinImpact(1);
    setSelectedHouse(null);
  };

  const inspecting = selectedSettlement !== null && !cinemaMode;
  const showChronicle = chronicleOpen && !notablesOpen && !overviewOpen && !cinemaMode;
  const showNotables = notablesOpen && !cinemaMode;
  const showOverview = overviewOpen && !cinemaMode;
  const showRightDrawer = showChronicle || showNotables || showOverview;
  const drawerW = showOverview ? OVERVIEW_W : CHRONICLE_W;

  // Live mode: fetch overview (ages, notables, institutions, artifacts, ruins) on connect and every ~25 simulated years.
  const lastOverviewYear = useRef<number>(-1);
  const { sessionId: liveSessionId, simulationYear: liveYear, refreshOverview } = live;
  useEffect(() => {
    lastOverviewYear.current = -1;
  }, [liveSessionId]);
  const wantsOverview = isLiveActive && liveYear >= 1;
  useEffect(() => {
    if (!wantsOverview) return;
    const last = lastOverviewYear.current;
    if (last >= 0 && liveYear - last < OVERVIEW_REFRESH_YEARS) return;
    lastOverviewYear.current = liveYear;
    void refreshOverview().then((y) => {
      if (y === null) lastOverviewYear.current = -1;
    });
  }, [wantsOverview, liveYear, refreshOverview]);
  const notables = dataset.metadata.notables;
  const notableIds = useMemo(() => new Set((notables ?? []).map((n) => n.id)), [notables]);
  // Drop the open sheet only if that person is gone (live refreshes replace the list but keep people).
  useEffect(() => {
    setSheetId((id) => (id !== null && !notableIds.has(id) ? null : id));
  }, [notableIds]);
  const sheetPerson = sheetId !== null ? (notables ?? []).find((n) => n.id === sheetId) ?? null : null;
  const insets = useMemo<Insets>(
    () =>
      cinemaMode
        ? { top: 0, right: 0, bottom: 0, left: 0 }
        : { top: topH, bottom: bottomH, left: 0, right: showRightDrawer && wide ? drawerW : 0 },
    [cinemaMode, topH, bottomH, showRightDrawer, wide, drawerW],
  );
  const hudInsets = useMemo<Insets>(() => ({ ...insets, left: inspecting ? INSPECTOR_W : 0 }), [insets, inspecting]);
  const seekPaused = (yr: number) => {
    anim.pause();
    anim.seekTo(yr);
    if (isLiveActive && live.runtimeStatus?.state === 'RUNNING') {
      void live.pauseBackend();
    }
  };
  const chronicle = (
    <ChroniclePanel
      events={dataset.events}
      houses={dataset.houses}
      ages={dataset.ages.length > 0 ? dataset.ages : (dataset.metadata.ages ?? [])}
      currentYear={currentYear}
      theme={theme}
      activeCategories={activeCategories}
      minImpact={minImpact}
      selectedHouse={selectedHouse}
      onToggleCategory={handleToggleCategory}
      onChangeMinImpact={setMinImpact}
      onSelectHouse={setSelectedHouse}
      onSelectEvent={handleSelectEvent}
      onJumpYear={seekPaused}
      onResetFilters={handleResetFilters}
    />
  );
  const barButton = 'inline-flex h-8 items-center gap-1.5 rounded-md border px-2.5 text-xs font-semibold hover:bg-black/10';

  return (
    <div
      className="relative h-screen w-screen overflow-hidden"
      style={{ backgroundColor: 'var(--bg-ground)', color: 'var(--text-primary)' }}
      onDragOver={(e) => {
        e.preventDefault();
        if (!importOpen) setWindowDragOver(true);
      }}
      onDragLeave={(e) => {
        if (e.currentTarget === e.target) setWindowDragOver(false);
      }}
      onDrop={(e) => {
        e.preventDefault();
        setWindowDragOver(false);
        const file = e.dataTransfer.files?.[0];
        if (file) void handleImportFile(file);
      }}
    >
      {/* The map fills the whole window; every panel floats over it. */}
      <main className="absolute inset-0">
        <WorldMapCanvas
          dataset={dataset}
          currentYear={currentYear}
          theme={theme}
          selectedHouse={selectedHouse}
          selectedSettlementId={selectedSettlementId}
          activeCategories={activeCategories}
          minImpact={minImpact}
          cinemaMode={cinemaMode}
          insets={insets}
          hudInsets={hudInsets}
          onSelectSettlement={setSelectedSettlementId}
          onOpenNotable={setSheetId}
        />
      </main>

      {!cinemaMode && (
        <div ref={topRef} className="absolute inset-x-0 top-0 z-30">
          <header className="hud-glass flex flex-wrap items-center justify-between gap-x-4 gap-y-2 !border-x-0 !border-t-0 px-4 py-2 !shadow-none">
            <div className="flex min-w-0 items-center gap-3">
              <CompassIcon className="h-6 w-6 shrink-0" style={{ color: 'var(--accent-gold)' }} />
              <div className="min-w-0">
                <h1 className="font-atlas text-sm font-bold leading-tight tracking-[0.14em]">DRAGON CONTINENT ATLAS</h1>
                <p className="truncate text-[11px]" style={{ color: 'var(--text-secondary)' }}>
                  {dataset.metadata.sourceLabel} · {dataset.metadata.years.toLocaleString()} years · Outcome:{' '}
                  <strong style={{ color: 'var(--text-primary)' }}>{dataset.metadata.outcome}</strong>
                </p>
              </div>
            </div>

            <nav className="flex flex-wrap items-center gap-1.5" aria-label="Atlas workspace actions">
              <button
                type="button"
                onClick={() => setWorldCreatorOpen(true)}
                className={barButton}
                style={{ borderColor: 'var(--accent-gold)', color: 'var(--accent-gold)' }}
              >
                Create World
              </button>
              <button
                type="button"
                onClick={() => setLivePanelOpen((o) => !o)}
                aria-pressed={livePanelOpen}
                className={barButton}
                style={{
                  borderColor: live.connectionState === 'connected' ? '#22c55e' : 'var(--accent-teal)',
                  color: live.connectionState === 'connected' ? '#22c55e' : 'var(--accent-teal)',
                }}
              >
                <span
                  className="h-2 w-2 rounded-full"
                  style={{ backgroundColor: live.connectionState === 'connected' ? '#22c55e' : 'var(--accent-teal)' }}
                />
                {isLiveActive ? 'Live Connected' : 'Live Server'}
              </button>
              <button
                type="button"
                onClick={() => setImportOpen(true)}
                className={barButton}
                style={{ borderColor: 'var(--accent-gold)', color: 'var(--accent-gold)' }}
              >
                <UploadAtlasIcon className="h-4 w-4" />
                Import .db / .json
              </button>
              <button
                type="button"
                onClick={() => setTheme((t) => (t === 'dark' ? 'parchment' : 'dark'))}
                className={barButton}
                style={{ borderColor: 'var(--border-subtle)' }}
                aria-label={`Switch to ${theme === 'dark' ? 'parchment' : 'night-ink'} atlas`}
              >
                <ThemeScrollIcon className="h-4 w-4" />
                {theme === 'dark' ? 'Parchment' : 'Night Ink'}
              </button>
              <button
                type="button"
                onClick={() => setCinemaMode(true)}
                className={barButton}
                style={{ borderColor: 'var(--border-subtle)' }}
                title="Clean Cinema Mode for recording (Shortcut: C)"
              >
                <CinemaIcon className="h-4 w-4" />
                <span className="hidden sm:inline">Cinema</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  setNotablesOpen(false);
                  setOverviewOpen(false);
                  setChronicleOpen((o) => !o);
                }}
                aria-pressed={showChronicle}
                className={barButton}
                style={
                  showChronicle
                    ? { borderColor: 'var(--accent-gold)', color: 'var(--accent-gold)', background: 'var(--accent-gold-bg)' }
                    : { borderColor: 'var(--border-strong)' }
                }
              >
                Chronicle
              </button>
              <button
                type="button"
                onClick={() => {
                  setOverviewOpen(false);
                  setNotablesOpen((o) => !o);
                }}
                aria-pressed={showNotables}
                className={barButton}
                style={
                  showNotables
                    ? { borderColor: 'var(--accent-gold)', color: 'var(--accent-gold)', background: 'var(--accent-gold-bg)' }
                    : { borderColor: 'var(--border-strong)' }
                }
              >
                Notables
              </button>
              <button
                type="button"
                onClick={() => {
                  setNotablesOpen(false);
                  setOverviewOpen((o) => !o);
                }}
                aria-pressed={showOverview}
                className={barButton}
                style={
                  showOverview
                    ? { borderColor: 'var(--accent-gold)', color: 'var(--accent-gold)', background: 'var(--accent-gold-bg)' }
                    : { borderColor: 'var(--border-strong)' }
                }
              >
                Overview
              </button>
            </nav>
          </header>
          {livePanelOpen && (
            <LiveControlBar
              live={live}
              displayYear={currentYear}
              speed={speed}
              lagYears={anim.lagYears}
              onStartNewWorld={handleStartNewLiveWorld}
              onFollowLive={handleFollowLive}
              onClosePanel={() => setLivePanelOpen(false)}
            />
          )}
        </div>
      )}

      {/* Year & era pill (kept in Cinema Mode) */}
      <div
        className="hud-glass pointer-events-none absolute left-1/2 z-20 -translate-x-1/2 rounded-lg px-4 py-1.5 text-center"
        style={{
          top: insets.top + 10,
          marginLeft: (hudInsets.left - insets.right) / 2,
          borderColor: currentFrame.dragonbondHouses > 0 ? 'var(--accent-gold)' : 'var(--border-strong)',
        }}
      >
        <div className="font-atlas text-lg font-bold leading-tight tracking-wider tabular-nums">
          YEAR {Math.round(currentYear).toLocaleString()}
        </div>
        <div className="text-[10px] font-semibold uppercase tracking-wide" style={{ color: 'var(--text-secondary)' }}>
          {isLiveActive
            ? `${BUFFER_STATUS_META[anim.bufferStatus].label.toUpperCase()} · Sim Y${live.simulationYear.toLocaleString()}`
            : currentFrame.dragonbondHouses > 0
              ? `Dragonbound Era (${currentFrame.dragonbondHouses} active house)`
              : 'Unbonded Age'}
          {selectedHouse ? ` · Tracking House ${selectedHouse}` : ''}
        </div>
      </div>

      {cinemaMode && (
        <>
          {cinemaHeadline && (
            <div
              className="hud-glass pointer-events-none absolute bottom-16 left-1/2 z-20 w-[min(680px,calc(100%-32px))] -translate-x-1/2 rounded-lg px-5 py-3 text-center"
              style={{ borderColor: getCategoryColor(cinemaHeadline.category, theme) }}
            >
              <div
                className="font-atlas text-xs font-bold uppercase tracking-wider"
                style={{ color: getCategoryColor(cinemaHeadline.category, theme) }}
              >
                Year {cinemaHeadline.year.toLocaleString()} · {cinemaHeadline.eventType.replace(/_/g, ' ')}
              </div>
              <p className="mt-1 text-sm leading-snug">{cinemaHeadline.summary}</p>
            </div>
          )}
          <div className="hud-glass absolute right-4 bottom-4 z-30 flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs">
            <button
              type="button"
              onClick={handleTogglePlay}
              className="inline-flex h-8 items-center gap-1 rounded px-2.5 font-semibold"
              style={{ backgroundColor: 'var(--accent-gold)', color: theme === 'dark' ? '#120e07' : '#fffdf8' }}
            >
              {playing ? <PauseIcon className="h-3.5 w-3.5" /> : <PlayIcon className="h-3.5 w-3.5" />}
              <span>{playing ? 'Pause' : 'Play'}</span>
            </button>
            <button
              type="button"
              onClick={handleCycleSpeed}
              className="h-8 rounded border px-2 font-semibold tabular-nums"
              style={{ borderColor: 'var(--border-subtle)' }}
            >
              {speed}x
            </button>
            <button
              type="button"
              onClick={() => setCinemaMode(false)}
              className="h-8 rounded border px-2.5 font-medium"
              style={{ borderColor: 'var(--border-subtle)' }}
            >
              Exit Cinema
            </button>
          </div>
        </>
      )}

      {/* Settlement inspector: left drawer between the top and bottom bars */}
      {selectedSettlement && inspecting && (
        <div
          className="pointer-events-none absolute left-0 z-30 *:pointer-events-auto"
          style={{ top: insets.top, bottom: insets.bottom, width: INSPECTOR_W }}
        >
          <SettlementInspector
            settlement={selectedSettlement}
            events={dataset.events}
            artifacts={dataset.metadata.artifacts}
            pantheon={dataset.metadata.pantheon}
            guilds={dataset.metadata.guilds}
            ancientCivilizations={dataset.metadata.ancientCivilizations}
            cultures={dataset.metadata.cultures}
            urbanDistricts={dataset.metadata.urbanDistricts}
            greatWonders={dataset.metadata.greatWonders}
            mapLandmarks={dataset.metadata.mapLandmarks}
            terrainScars={dataset.metadata.terrainScars}
            institutions={dataset.metadata.institutions}
            memories={dataset.metadata.memories}
            biomeGrid={dataset.metadata.biomeGrid}
            currentYear={currentYear}
            theme={theme}
            selectedHouse={selectedHouse}
            onTrackHouse={setSelectedHouse}
            onJumpYear={seekPaused}
            onClose={() => setSelectedSettlementId(null)}
            onOpenPerson={setSheetId}
            notableIds={notableIds}
          />
        </div>
      )}

      {/* Chronicle / Notables: right drawer (docked on wide screens, overlay on narrow ones) */}
      {showRightDrawer && (
        <>
          {!wide && <div className="absolute inset-0 z-30 bg-black/50" onClick={() => { setChronicleOpen(false); setNotablesOpen(false); setOverviewOpen(false); }} aria-hidden="true" />}
          <div
            className="absolute right-0 z-40 shadow-2xl"
            style={{ top: wide ? insets.top : 0, bottom: wide ? insets.bottom : 0, width: `min(${drawerW}px, 100vw)` }}
          >
            {!wide && (
              <button
                type="button"
                onClick={() => { setChronicleOpen(false); setNotablesOpen(false); setOverviewOpen(false); }}
                aria-label="Close panel"
                className="absolute top-3 right-3 z-50 rounded border p-1.5"
                style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border-strong)' }}
              >
                <CloseIcon className="h-4 w-4" />
              </button>
            )}
            {showOverview ? (
              <OverviewDrawer
                dataset={dataset}
                currentYear={currentYear}
                maxYear={maxYear}
                theme={theme}
                notableIds={notableIds}
                selectedHouse={selectedHouse}
                onSelectHouse={setSelectedHouse}
                onOpenPerson={setSheetId}
                onSelectSettlement={setSelectedSettlementId}
                onSeekYear={seekPaused}
              />
            ) : showNotables ? (
              <NotablesDrawer notables={notables ?? []} currentYear={currentYear} selectedId={sheetId} onOpen={setSheetId} />
            ) : (
              chronicle
            )}
          </div>
        </>
      )}

      {/* Bottom: collapsible world stats above a slim full-width timeline */}
      {!cinemaMode && (
        <div ref={bottomRef} className="absolute inset-x-0 bottom-0 z-30">
          <div className="absolute bottom-full mb-3" style={{ left: (inspecting ? INSPECTOR_W : 0) + 12 }}>
            {statsOpen ? (
              <section className="hud-glass w-[min(560px,calc(100vw-24px))] rounded-lg p-3" aria-label="World statistics">
                <div className="mb-2 flex items-center justify-between">
                  <h2 className="font-atlas text-[11px] font-bold tracking-wider" style={{ color: 'var(--accent-gold)' }}>
                    WORLD STATISTICS
                  </h2>
                  <button
                    type="button"
                    onClick={() => setStatsOpen(false)}
                    aria-label="Collapse world statistics"
                    className="rounded px-1.5 text-xs hover:bg-black/10"
                  >
                    ▾
                  </button>
                </div>
                <div className="mb-2 grid grid-cols-4 gap-3 text-xs">
                  <div>
                    <div className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>Population</div>
                    <div className="text-base font-bold tabular-nums" style={{ color: 'var(--accent-teal)' }}>
                      {currentFrame.totalPopulation.toLocaleString()}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>Wyrm Brood</div>
                    <div className="text-base font-bold tabular-nums" style={{ color: 'var(--accent-crimson)' }}>
                      {currentFrame.dragonPopulation.toLocaleString()}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>Active Towns</div>
                    <div className="text-base font-bold tabular-nums">{currentFrame.activeSettlements}</div>
                  </div>
                  <div>
                    <div className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>Avg Tech</div>
                    <div className="text-base font-bold tabular-nums">{currentFrame.avgTechLevel.toFixed(1)}</div>
                  </div>
                </div>
                <PopulationChart
                  snapshots={dataset.snapshots}
                  currentYear={currentYear}
                  maxYear={maxYear}
                  theme={theme}
                  onSeekYear={seekPaused}
                />
              </section>
            ) : (
              <button
                type="button"
                onClick={() => setStatsOpen(true)}
                aria-expanded={false}
                className="hud-glass rounded-full px-3 py-1.5 text-xs"
              >
                <span aria-hidden="true">▴ </span>
                <strong className="tabular-nums" style={{ color: 'var(--accent-teal)' }}>
                  {currentFrame.totalPopulation.toLocaleString()}
                </strong>{' '}
                people ·{' '}
                <strong className="tabular-nums" style={{ color: 'var(--accent-crimson)' }}>
                  {currentFrame.dragonPopulation.toLocaleString()}
                </strong>{' '}
                wyrms
              </button>
            )}
          </div>
          <div className="hud-glass !border-x-0 !border-b-0 !shadow-none">
            <TimelineScrubber
              currentYear={currentYear}
              maxYear={maxYear}
              playing={playing}
              speed={speed}
              theme={theme}
              majorEvents={dataset.majorEvents}
              ages={dataset.ages.length > 0 ? dataset.ages : (dataset.metadata.ages ?? [])}
              selectedHouse={selectedHouse}
              isLiveMode={isLiveActive}
              isAtLiveEdge={anim.isAtLiveEdge}
              followLive={anim.followLive}
              bufferStatus={anim.bufferStatus}
              lagYears={anim.lagYears}
              onChangeYear={seekPaused}
              onTogglePlay={handleTogglePlay}
              onStepYear={() => void handleStepYear()}
              onChangeSpeed={handleChangeSpeed}
              onJumpPrevMajor={jumpPrevMajor}
              onJumpNextMajor={jumpNextMajor}
              onFollowLive={handleFollowLive}
            />
          </div>
        </div>
      )}

      {windowDragOver && (
        <div className="pointer-events-none fixed inset-0 z-50 flex items-center justify-center bg-black/70">
          <div
            className="rounded-md border-2 border-dashed px-8 py-6 text-center"
            style={{ backgroundColor: 'var(--bg-panel)', borderColor: 'var(--accent-gold)' }}
          >
            <p className="font-atlas text-lg font-bold">Drop Simulation File to Load</p>
            <p className="mt-1 text-xs" style={{ color: 'var(--text-secondary)' }}>
              Supports SimWorld SQLite (.db), Web JSON (.json), and EventLog (.jsonl)
            </p>
          </div>
        </div>
      )}

      <ImportModal
        open={importOpen}
        loadingFile={loadingFile}
        errorMessage={importError}
        onImportFile={(file) => void handleImportFile(file)}
        onGenerateMock={(seed) => {
          if (live.sessionId) {
            live.disconnectOnly();
          }
          const mock = generateMockDataset(seed, 1000);
          setStaticDataset(mock);
          anim.resetToYear(180, false);
          setSelectedHouse(null);
          setSelectedSettlementId(null);
        }}
        onClose={() => {
          setImportOpen(false);
          setImportError(null);
        }}
      />

      {sheetPerson && (
        <CharacterSheet
          notable={sheetPerson}
          events={dataset.events}
          currentYear={currentYear}
          onClose={() => setSheetId(null)}
          onJumpYear={seekPaused}
        />
      )}

      <WorldCreatorModal
        open={worldCreatorOpen}
        apiBaseUrl={live.apiBaseUrl}
        onClose={() => setWorldCreatorOpen(false)}
        onWorldStarted={(sessionId) => {
          setLivePanelOpen(true);
          live.attachSession(sessionId);
          anim.resetToYear(1, true, true);
          void live.setBackendSpeed(speed);
        }}
      />
    </div>
  );
}
