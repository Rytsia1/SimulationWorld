import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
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
import { PopulationChart } from './components/PopulationChart';
import { SettlementInspector } from './components/SettlementInspector';
import {
  PLAYBACK_SPEEDS,
  TimelineScrubber,
  type PlaybackSpeed,
} from './components/TimelineScrubber';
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

export function App() {
  const [dataset, setDataset] = useState<SimulationDataset>(() => generateMockDataset(1042, 1000));
  const [currentYear, setCurrentYear] = useState<number>(180);
  const [playing, setPlaying] = useState<boolean>(false);
  const [speed, setSpeed] = useState<PlaybackSpeed>(4);
  const [theme, setTheme] = useState<ThemeMode>('dark');
  const [cinemaMode, setCinemaMode] = useState<boolean>(false);
  const [mobileChronicleOpen, setMobileChronicleOpen] = useState<boolean>(false);

  // Story & inspection filters
  const [activeCategories, setActiveCategories] = useState<Set<EventCategory>>(
    () => new Set(ALL_EVENT_CATEGORIES),
  );
  const [minImpact, setMinImpact] = useState<number>(6);
  const [selectedHouse, setSelectedHouse] = useState<string | null>(null);
  const [selectedSettlementId, setSelectedSettlementId] = useState<number | null>(null);

  // Import state
  const [importOpen, setImportOpen] = useState<boolean>(false);
  const [loadingFile, setLoadingFile] = useState<string | null>(null);
  const [importError, setImportError] = useState<string | null>(null);
  const [windowDragOver, setWindowDragOver] = useState<boolean>(false);

  const maxYear = Math.max(1, dataset.metadata.years);

  // Sync theme attribute on document root
  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
  }, [theme]);

  // Smooth requestAnimationFrame animation loop (1x / 2x / 4x / 8x / 16x / 20x).
  // Frontend controls displayYear (currentYear) and strictly clamps at simulationYear (maxYear)
  // without fabricating future years.
  const speedRef = useRef(speed);
  speedRef.current = speed;
  const maxYearRef = useRef(maxYear);
  maxYearRef.current = maxYear;

  useEffect(() => {
    if (!playing) return;
    let rafId = 0;
    let lastTs = performance.now();

    const step = (now: number) => {
      const dt = Math.min(0.1, (now - lastTs) / 1000);
      lastTs = now;
      setCurrentYear((prev) => {
        const next = prev + dt * speedRef.current;
        if (next >= maxYearRef.current) {
          setPlaying(false);
          return maxYearRef.current;
        }
        return next;
      });
      rafId = requestAnimationFrame(step);
    };
    rafId = requestAnimationFrame(step);
    return () => cancelAnimationFrame(rafId);
  }, [playing]);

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
      setPlaying(false);
      setCurrentYear(next.year);
      if (next.settlementId !== null) setSelectedSettlementId(next.settlementId);
    }
  }, [filteredMajorEvents, dataset.majorEvents, currentYear]);

  const jumpPrevMajor = useCallback(() => {
    const pool = filteredMajorEvents.length > 0 ? filteredMajorEvents : dataset.majorEvents;
    for (let i = pool.length - 1; i >= 0; i--) {
      if (pool[i].year < Math.ceil(currentYear)) {
        setPlaying(false);
        setCurrentYear(pool[i].year);
        if (pool[i].settlementId !== null) setSelectedSettlementId(pool[i].settlementId);
        return;
      }
    }
  }, [filteredMajorEvents, dataset.majorEvents, currentYear]);

  // Keyboard shortcuts: Space (play/pause), [ / ] (prev/next major), C (cinema), Escape (close overlays)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return;

      if (e.code === 'Space') {
        e.preventDefault();
        setPlaying((p) => {
          if (!p && currentYear >= maxYear) setCurrentYear(0);
          return !p;
        });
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
  }, [currentYear, maxYear, jumpNextMajor, jumpPrevMajor, importOpen, mobileChronicleOpen, selectedSettlementId, cinemaMode]);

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
      setDataset(loaded);
      setCurrentYear(Math.min(180, loaded.metadata.years));
      setPlaying(false);
      setSelectedHouse(null);
      setSelectedSettlementId(null);
      setImportOpen(false);
    } catch (err) {
      setImportError(err instanceof Error ? err.message : 'Unable to parse the selected file.');
    } finally {
      setLoadingFile(null);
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
    setPlaying(false);
    setCurrentYear(ev.year);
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
                {currentFrame.dragonbondHouses > 0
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
                    onClick={() => {
                      if (!playing && currentYear >= maxYear) setCurrentYear(0);
                      setPlaying((p) => !p);
                    }}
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
                    onClick={() =>
                      setSpeed((s) => {
                        const idx = PLAYBACK_SPEEDS.indexOf(s);
                        return PLAYBACK_SPEEDS[(idx + 1) % PLAYBACK_SPEEDS.length];
                      })
                    }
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
                  setPlaying(false);
                  setCurrentYear(yr);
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
                      setPlaying(false);
                      setCurrentYear(yr);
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
                onChangeYear={(yr) => {
                  setPlaying(false);
                  setCurrentYear(yr);
                }}
                onTogglePlay={() => {
                  if (!playing && currentYear >= maxYear) {
                    setCurrentYear(0);
                  }
                  setPlaying((p) => !p);
                }}
                onChangeSpeed={setSpeed}
                onJumpPrevMajor={jumpPrevMajor}
                onJumpNextMajor={jumpNextMajor}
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
          const mock = generateMockDataset(seed, 1000);
          setDataset(mock);
          setCurrentYear(180);
          setPlaying(false);
          setSelectedHouse(null);
          setSelectedSettlementId(null);
        }}
        onClose={() => {
          setImportOpen(false);
          setImportError(null);
        }}
      />
    </div>
  );
}
