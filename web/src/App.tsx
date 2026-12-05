import { useCallback, useEffect, useMemo, useState } from 'react';
import { ChroniclePanel } from './components/ChroniclePanel';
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
import { LiveControlBar } from './components/LiveControlBar';
import { PopulationChart } from './components/PopulationChart';
import { SettlementInspector } from './components/SettlementInspector';
import { TimelineScrubber } from './components/TimelineScrubber';
import { WorldCreatorModal } from './components/WorldCreatorModal';
import { WorldMapCanvas } from './components/WorldMapCanvas';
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
import {
  BUFFER_STATUS_META,
  computeThroughputComparison,
} from './live/animationState';

export function App() {
  const [staticDataset, setStaticDataset] = useState<SimulationDataset>(() =>
    generateMockDataset(1042, 1000),
  );
  const [livePanelOpen, setLivePanelOpen] = useState<boolean>(false);
  const [theme, setTheme] = useState<ThemeMode>('dark');
  const [cinemaMode, setCinemaMode] = useState<boolean>(false);
  const [mobileChronicleOpen, setMobileChronicleOpen] = useState<boolean>(false);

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

  // Independent comparison of backend engine throughput vs. frontend animation speed (7.6)
  const throughput = useMemo(
    () =>
      computeThroughputComparison({
        isLiveMode: isLiveActive,
        playing,
        selectedAnimationSpeed: speed,
        effectiveDisplayRate: anim.effectiveDisplayRate,
        engineActualTps: live.runtimeStatus?.actual_ticks_per_sec ?? 0,
        engineTargetTps: live.runtimeStatus?.target_ticks_per_sec ?? 20,
        engineState: live.runtimeStatus?.state,
      }),
    [
      isLiveActive,
      playing,
      speed,
      anim.effectiveDisplayRate,
      live.runtimeStatus?.actual_ticks_per_sec,
      live.runtimeStatus?.target_ticks_per_sec,
      live.runtimeStatus?.state,
    ],
  );

  // Keep live buffer retention anchor aligned with current displayYear
  useEffect(() => {
    live.setDisplayYearHint(currentYear);
  }, [live, currentYear]);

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
      if (next.settlementId !== null) setSelectedSettlementId(next.settlementId);
    }
  }, [filteredMajorEvents, dataset.majorEvents, currentYear, anim]);

  const jumpPrevMajor = useCallback(() => {
    const pool = filteredMajorEvents.length > 0 ? filteredMajorEvents : dataset.majorEvents;
    for (let i = pool.length - 1; i >= 0; i--) {
      if (pool[i].year < Math.ceil(currentYear)) {
        anim.pause();
        anim.seekTo(pool[i].year);
        if (pool[i].settlementId !== null) setSelectedSettlementId(pool[i].settlementId);
        return;
      }
    }
  }, [filteredMajorEvents, dataset.majorEvents, currentYear, anim]);

  // Keyboard shortcuts: Space (play/pause), [ / ] (prev/next major), C (cinema), Escape (close overlays)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return;

      if (e.code === 'Space') {
        e.preventDefault();
        anim.togglePlay();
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
        else if (mobileChronicleOpen) setMobileChronicleOpen(false);
        else if (selectedSettlementId !== null) setSelectedSettlementId(null);
        else if (cinemaMode) setCinemaMode(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [anim, jumpNextMajor, jumpPrevMajor, importOpen, mobileChronicleOpen, selectedSettlementId, cinemaMode]);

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

  const handleStartNewLiveWorld = async (seed: number, targetTicksPerSec: number) => {
    setSelectedHouse(null);
    setSelectedSettlementId(null);
    const ok = await live.startNewSession({ seed, targetTicksPerSec, autoStart: true });
    if (ok) {
      anim.resetToYear(1, true);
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
    if (ev.settlementId !== null) {
      setSelectedSettlementId(ev.settlementId);
    }
    setMobileChronicleOpen(false);
  };

  const handleResetFilters = () => {
    setActiveCategories(new Set(ALL_EVENT_CATEGORIES));
    setMinImpact(1);
    setSelectedHouse(null);
  };

  return (
    <div
      className="flex h-screen w-screen flex-col overflow-hidden"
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
      {/* Top Atlas Header Bar (hidden in Cinema Mode) */}
      {!cinemaMode && (
        <header
          className="flex flex-wrap items-center justify-between gap-3 border-b px-4 py-2.5"
          style={{
            backgroundColor: 'var(--bg-panel)',
            borderColor: 'var(--border-subtle)',
          }}
        >
          <div className="flex items-center gap-3">
            <CompassIcon className="h-6 w-6 shrink-0" style={{ color: 'var(--accent-gold)' }} />
            <div>
              <h1 className="font-atlas text-base font-bold leading-tight tracking-wide">
                Dragon Continent Atlas
              </h1>
              <p className="text-[11px]" style={{ color: 'var(--text-secondary)' }}>
                {dataset.metadata.sourceLabel} · {dataset.metadata.years.toLocaleString()} years · Outcome:{' '}
                <strong style={{ color: 'var(--text-primary)' }}>{dataset.metadata.outcome}</strong>
              </p>
            </div>
          </div>

          <nav className="flex flex-wrap items-center gap-2" aria-label="Atlas workspace actions">
            <button
              type="button"
              onClick={() => setWorldCreatorOpen(true)}
              className="inline-flex h-9 items-center gap-1.5 rounded border px-3 text-xs font-semibold hover:bg-black/15"
              style={{
                borderColor: 'var(--accent-gold)',
                color: 'var(--accent-gold)',
              }}
            >
              <span>Create World</span>
            </button>

            <button
              type="button"
              onClick={() => setLivePanelOpen((o) => !o)}
              className="inline-flex h-9 items-center gap-1.5 rounded border px-3 text-xs font-semibold hover:bg-black/15"
              style={{
                borderColor:
                  live.connectionState === 'connected' ? '#22c55e' : 'var(--accent-teal)',
                color:
                  live.connectionState === 'connected' ? '#22c55e' : 'var(--accent-teal)',
              }}
            >
              <span
                className="h-2 w-2 rounded-full"
                style={{
                  backgroundColor:
                    live.connectionState === 'connected' ? '#22c55e' : 'var(--accent-teal)',
                }}
              />
              <span>{isLiveActive ? 'Live Connected' : 'Live Server'}</span>
            </button>

            <button
              type="button"
              onClick={() => setImportOpen(true)}
              className="inline-flex h-9 items-center gap-1.5 rounded border px-3 text-xs font-semibold hover:bg-black/15"
              style={{
                borderColor: 'var(--accent-gold)',
                color: 'var(--accent-gold)',
              }}
            >
              <UploadAtlasIcon className="h-4 w-4" />
              <span>Import .db / .json</span>
            </button>

            <button
              type="button"
              onClick={() => setTheme((t) => (t === 'dark' ? 'parchment' : 'dark'))}
              className="inline-flex h-9 items-center gap-1.5 rounded border px-3 text-xs font-medium hover:bg-black/15"
              style={{
                borderColor: 'var(--border-subtle)',
                color: 'var(--text-primary)',
              }}
              aria-label={`Switch to ${theme === 'dark' ? 'Parchment Modern' : 'Dark Cartographic'} theme`}
            >
              <ThemeScrollIcon className="h-4 w-4" />
              <span>{theme === 'dark' ? 'Parchment' : 'Dark Map'}</span>
            </button>

            <button
              type="button"
              onClick={() => setCinemaMode(true)}
              className="inline-flex h-9 items-center gap-1.5 rounded border px-3 text-xs font-medium hover:bg-black/15"
              style={{
                borderColor: 'var(--border-subtle)',
                color: 'var(--text-primary)',
              }}
              title="Enter clean Cinema Mode for video recording (Shortcut: C)"
            >
              <CinemaIcon className="h-4 w-4" />
              <span className="hidden sm:inline">Cinema Mode</span>
            </button>

            <button
              type="button"
              onClick={() => setMobileChronicleOpen(true)}
              className="inline-flex h-9 items-center rounded border px-3 text-xs font-semibold lg:hidden"
              style={{
                borderColor: 'var(--border-strong)',
                color: 'var(--text-primary)',
              }}
            >
              Chronicle
            </button>
          </nav>
        </header>
      )}

      {/* Live Backend Control Bar (Simulation Engine Controls & Throughput Meter) */}
      {!cinemaMode && livePanelOpen && (
        <LiveControlBar
          live={live}
          displayYear={currentYear}
          bufferStatus={anim.bufferStatus}
          throughput={throughput}
          lagYears={anim.lagYears}
          onStartNewWorld={handleStartNewLiveWorld}
          onFollowLive={anim.jumpToLive}
          onClosePanel={() => setLivePanelOpen(false)}
        />
      )}

      {/* Main Content Split: Animated Map + Telemetry on Left, Chronicle Feed on Right */}
      <main className="relative flex min-h-0 flex-1 overflow-hidden">
        <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
          {/* Interactive 2D Continent Map */}
          <div className="relative min-h-0 flex-1">
            <WorldMapCanvas
              dataset={dataset}
              currentYear={currentYear}
              theme={theme}
              selectedHouse={selectedHouse}
              selectedSettlementId={selectedSettlementId}
              activeCategories={activeCategories}
              minImpact={minImpact}
              cinemaMode={cinemaMode}
              onSelectSettlement={setSelectedSettlementId}
            />

            {/* Floating Live Year & Era Pill (both Standard and Cinema Mode) */}
            <div
              className="pointer-events-none absolute top-3 left-1/2 z-20 -translate-x-1/2 rounded border px-4 py-1.5 text-center shadow-lg"
              style={{
                backgroundColor: 'var(--bg-panel)',
                borderColor: currentFrame.dragonbondHouses > 0 ? 'var(--accent-gold)' : 'var(--border-strong)',
              }}
            >
              <div className="font-atlas text-lg font-bold tracking-wider tabular-nums leading-tight">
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

            {/* Cinema Mode Floating Event Headline & Minimal Controls */}
            {cinemaMode && (
              <>
                {cinemaHeadline && (
                  <div
                    className="pointer-events-none absolute bottom-16 left-1/2 z-20 w-[min(680px,calc(100%-32px))] -translate-x-1/2 rounded border px-5 py-3 text-center shadow-xl"
                    style={{
                      backgroundColor: 'var(--bg-panel)',
                      borderColor: getCategoryColor(cinemaHeadline.category, theme),
                    }}
                  >
                    <div
                      className="font-atlas text-xs font-bold uppercase tracking-wider"
                      style={{ color: getCategoryColor(cinemaHeadline.category, theme) }}
                    >
                      Year {cinemaHeadline.year.toLocaleString()} · {cinemaHeadline.eventType.replace(/_/g, ' ')}
                    </div>
                    <p className="mt-1 text-sm leading-snug" style={{ color: 'var(--text-primary)' }}>
                      {cinemaHeadline.summary}
                    </p>
                  </div>
                )}

                <div
                  className="absolute right-4 bottom-4 z-30 flex items-center gap-2 rounded border px-2.5 py-1.5 text-xs shadow-lg"
                  style={{
                    backgroundColor: 'var(--bg-panel)',
                    borderColor: 'var(--border-strong)',
                  }}
                >
                  <button
                    type="button"
                    onClick={anim.togglePlay}
                    className="inline-flex h-8 items-center gap-1 rounded px-2.5 font-semibold"
                    style={{
                      backgroundColor: 'var(--accent-gold)',
                      color: theme === 'dark' ? '#120e07' : '#fffdf8',
                    }}
                  >
                    {playing ? <PauseIcon className="h-3.5 w-3.5" /> : <PlayIcon className="h-3.5 w-3.5" />}
                    <span>{playing ? 'Pause' : 'Play'}</span>
                  </button>
                  <button
                    type="button"
                    onClick={anim.cycleSpeed}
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

            {/* Settlement Inspector Drawer */}
            {selectedSettlement && !cinemaMode && (
              <SettlementInspector
                settlement={selectedSettlement}
                events={dataset.events}
                artifacts={dataset.metadata.artifacts}
                pantheon={dataset.metadata.pantheon}
                guilds={dataset.metadata.guilds}
                ancientCivilizations={dataset.metadata.ancientCivilizations}
                cultures={dataset.metadata.cultures}
                currentYear={currentYear}
                theme={theme}
                selectedHouse={selectedHouse}
                onTrackHouse={setSelectedHouse}
                onJumpYear={(yr) => {
                  anim.pause();
                  anim.seekTo(yr);
                }}
                onClose={() => setSelectedSettlementId(null)}
              />
            )}
          </div>

          {/* Live Scoreboard + Human Population vs. Dragon Threat Chart + Scrubber */}
          {!cinemaMode && (
            <section
              aria-label="Live telemetry scoreboard and timeline controls"
              className="shrink-0"
            >
              <div
                className="grid grid-cols-1 items-center gap-3 border-t px-4 py-2.5 md:grid-cols-[260px_1fr]"
                style={{
                  backgroundColor: 'var(--bg-ground)',
                  borderColor: 'var(--border-subtle)',
                }}
              >
                {/* Live Scoreboard Metrics */}
                <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs">
                  <div>
                    <div className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
                      Human Population
                    </div>
                    <div className="text-base font-bold tabular-nums" style={{ color: 'var(--accent-teal)' }}>
                      {currentFrame.totalPopulation.toLocaleString()}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
                      Wild Wyrm Brood
                    </div>
                    <div className="text-base font-bold tabular-nums" style={{ color: 'var(--accent-crimson)' }}>
                      {currentFrame.dragonPopulation.toLocaleString()}
                    </div>
                  </div>
                  <div className="text-[11px]" style={{ color: 'var(--text-secondary)' }}>
                    Active Towns:{' '}
                    <strong className="tabular-nums" style={{ color: 'var(--text-primary)' }}>
                      {currentFrame.activeSettlements}
                    </strong>
                  </div>
                  <div className="text-[11px]" style={{ color: 'var(--text-secondary)' }}>
                    Avg Tech:{' '}
                    <strong className="tabular-nums" style={{ color: 'var(--text-primary)' }}>
                      {currentFrame.avgTechLevel.toFixed(1)}
                    </strong>
                  </div>
                </div>

                {/* Dual-Series Sparkline / Area Chart */}
                <div>
                  <div className="mb-1 flex flex-wrap items-center justify-between gap-2 text-[11px]">
                    <span className="font-semibold" style={{ color: 'var(--text-primary)' }}>
                      Human Population vs. Wild Dragon Brood (click chart to scrub)
                    </span>
                    <div className="flex items-center gap-3 text-[10px]" style={{ color: 'var(--text-secondary)' }}>
                      <span className="inline-flex items-center gap-1">
                        <span className="h-2 w-2 rounded-full" style={{ backgroundColor: 'var(--accent-teal)' }} />
                        Humans
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <span className="h-2 w-2 rounded-full" style={{ backgroundColor: 'var(--accent-crimson)' }} />
                        Dragons
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <span className="h-2 w-2 rounded-sm" style={{ backgroundColor: 'var(--accent-gold)' }} />
                        Dragonbond Era
                      </span>
                    </div>
                  </div>
                  <PopulationChart
                    snapshots={dataset.snapshots}
                    currentYear={currentYear}
                    maxYear={maxYear}
                    theme={theme}
                    onSeekYear={(yr) => {
                      anim.pause();
                      anim.seekTo(yr);
                    }}
                  />
                </div>
              </div>

              <TimelineScrubber
                currentYear={currentYear}
                maxYear={maxYear}
                playing={playing}
                speed={speed}
                theme={theme}
                majorEvents={dataset.majorEvents}
                ages={dataset.ages}
                selectedHouse={selectedHouse}
                isLiveMode={isLiveActive}
                isAtLiveEdge={anim.isAtLiveEdge}
                followLive={anim.followLive}
                bufferStatus={anim.bufferStatus}
                lagYears={anim.lagYears}
                onChangeYear={(yr) => {
                  anim.pause();
                  anim.seekTo(yr);
                }}
                onTogglePlay={anim.togglePlay}
                onChangeSpeed={anim.setSpeed}
                onJumpPrevMajor={jumpPrevMajor}
                onJumpNextMajor={jumpNextMajor}
                onFollowLive={anim.jumpToLive}
              />
            </section>
          )}
        </div>

        {/* Desktop Chronicle Sidebar */}
        {!cinemaMode && (
          <div className="hidden w-96 shrink-0 lg:block">
            <ChroniclePanel
              events={dataset.events}
              houses={dataset.houses}
              currentYear={currentYear}
              theme={theme}
              activeCategories={activeCategories}
              minImpact={minImpact}
              selectedHouse={selectedHouse}
              onToggleCategory={handleToggleCategory}
              onChangeMinImpact={setMinImpact}
              onSelectHouse={setSelectedHouse}
              onSelectEvent={handleSelectEvent}
              onResetFilters={handleResetFilters}
            />
          </div>
        )}

        {/* Mobile Chronicle Drawer */}
        {mobileChronicleOpen && !cinemaMode && (
          <div
            className="fixed inset-0 z-40 flex justify-end bg-black/60 lg:hidden"
            onClick={(e) => {
              if (e.target === e.currentTarget) setMobileChronicleOpen(false);
            }}
          >
            <div className="relative h-full w-full max-w-sm">
              <button
                type="button"
                onClick={() => setMobileChronicleOpen(false)}
                aria-label="Close chronicle panel"
                className="absolute top-3 right-3 z-50 rounded border p-1.5"
                style={{
                  backgroundColor: 'var(--bg-elevated)',
                  borderColor: 'var(--border-strong)',
                  color: 'var(--text-primary)',
                }}
              >
                <CloseIcon className="h-4 w-4" />
              </button>
              <ChroniclePanel
                events={dataset.events}
                houses={dataset.houses}
                currentYear={currentYear}
                theme={theme}
                activeCategories={activeCategories}
                minImpact={minImpact}
                selectedHouse={selectedHouse}
                onToggleCategory={handleToggleCategory}
                onChangeMinImpact={setMinImpact}
                onSelectHouse={setSelectedHouse}
                onSelectEvent={handleSelectEvent}
                onResetFilters={handleResetFilters}
              />
            </div>
          </div>
        )}
      </main>

      {/* Window-wide drag-and-drop overlay */}
      {windowDragOver && (
        <div className="pointer-events-none fixed inset-0 z-50 flex items-center justify-center bg-black/70">
          <div
            className="rounded-md border-2 border-dashed px-8 py-6 text-center"
            style={{
              backgroundColor: 'var(--bg-panel)',
              borderColor: 'var(--accent-gold)',
            }}
          >
            <p className="font-atlas text-lg font-bold">Drop Simulation File to Load</p>
            <p className="mt-1 text-xs" style={{ color: 'var(--text-secondary)' }}>
              Supports SimWorld SQLite (.db), Web JSON (.json), and EventLog (.jsonl)
            </p>
          </div>
        </div>
      )}

      {/* Import & Mock World Modal */}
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

      {/* Phase 12: World Generation Interface & Quality Control Modal */}
      <WorldCreatorModal
        open={worldCreatorOpen}
        apiBaseUrl={live.apiBaseUrl}
        onClose={() => setWorldCreatorOpen(false)}
        onWorldStarted={(sessionId) => {
          setLivePanelOpen(true);
          live.attachSession(sessionId);
        }}
      />
    </div>
  );
}
