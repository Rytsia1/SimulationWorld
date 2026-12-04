import { useMemo } from 'react';
import { getCategoryColor, type HistoryEvent, type ThemeMode } from '../data/types';
import { PauseIcon, PlayIcon, StepNextIcon, StepPrevIcon } from './Icons';

export type PlaybackSpeed = 1 | 10 | 100;

interface TimelineScrubberProps {
  currentYear: number;
  maxYear: number;
  playing: boolean;
  speed: PlaybackSpeed;
  theme: ThemeMode;
  majorEvents: HistoryEvent[];
  selectedHouse: string | null;
  onChangeYear: (year: number) => void;
  onTogglePlay: () => void;
  onChangeSpeed: (speed: PlaybackSpeed) => void;
  onJumpPrevMajor: () => void;
  onJumpNextMajor: () => void;
}

const SPEEDS: readonly PlaybackSpeed[] = [1, 10, 100];

export function TimelineScrubber({
  currentYear,
  maxYear,
  playing,
  speed,
  theme,
  majorEvents,
  selectedHouse,
  onChangeYear,
  onTogglePlay,
  onChangeSpeed,
  onJumpPrevMajor,
  onJumpNextMajor,
}: TimelineScrubberProps) {
  // Deduplicate markers per visual bucket so 10,000-year runs render crisply without DOM bloat
  const markers = useMemo(() => {
    const safeMax = Math.max(1, maxYear);
    const buckets = new Map<number, HistoryEvent>();
    for (const ev of majorEvents) {
      const bucket = Math.round((ev.year / safeMax) * 180);
      const prev = buckets.get(bucket);
      const evMatchesHouse = selectedHouse !== null && ev.houseHint === selectedHouse;
      const prevMatchesHouse = prev ? selectedHouse !== null && prev.houseHint === selectedHouse : false;
      if (
        !prev ||
        (evMatchesHouse && !prevMatchesHouse) ||
        (evMatchesHouse === prevMatchesHouse && ev.impactScore > prev.impactScore)
      ) {
        buckets.set(bucket, ev);
      }
    }
    return Array.from(buckets.values());
  }, [majorEvents, maxYear, selectedHouse]);

  return (
    <div
      className="flex flex-col gap-2 border-t px-4 py-3"
      style={{
        backgroundColor: 'var(--bg-panel)',
        borderColor: 'var(--border-subtle)',
      }}
    >
      {/* Major event markers track (impact_score >= 8) */}
      <div className="relative mx-1 h-4" aria-hidden="false">
        {markers.map((ev) => {
          const leftPct = (ev.year / Math.max(1, maxYear)) * 100;
          const isHouseMatch = selectedHouse !== null && ev.houseHint === selectedHouse;
          const dimmed = selectedHouse !== null && !isHouseMatch;
          const color = isHouseMatch
            ? 'var(--accent-gold)'
            : getCategoryColor(ev.category, theme);
          return (
            <button
              key={ev.id}
              type="button"
              onClick={() => onChangeYear(ev.year)}
              title={`Year ${ev.year}: [${ev.impactScore}] ${ev.summary}`}
              aria-label={`Jump to Year ${ev.year}: ${ev.eventType}`}
              className="absolute bottom-0 -translate-x-1/2 rounded-t transition-transform hover:scale-y-125"
              style={{
                left: `${leftPct}%`,
                width: ev.impactScore >= 10 || isHouseMatch ? '4px' : '2.5px',
                height: ev.impactScore >= 10 || isHouseMatch ? '14px' : '9px',
                backgroundColor: color,
                opacity: dimmed ? 0.2 : 0.9,
              }}
            />
          );
        })}
      </div>

      {/* Main slider */}
      <div className="flex items-center gap-3">
        <span className="w-12 text-right font-atlas text-xs tabular-nums" style={{ color: 'var(--text-secondary)' }}>
          Yr 0
        </span>
        <input
          type="range"
          min={0}
          max={maxYear}
          step={1}
          value={Math.round(currentYear)}
          onChange={(e) => onChangeYear(Number(e.target.value))}
          className="timeline-range flex-1"
          aria-label="Simulation year timeline scrubber"
        />
        <span className="w-16 font-atlas text-xs tabular-nums" style={{ color: 'var(--text-secondary)' }}>
          Yr {maxYear.toLocaleString()}
        </span>
      </div>

      {/* Transport controls row */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onJumpPrevMajor}
            className="inline-flex h-9 items-center gap-1.5 rounded border px-2.5 text-xs font-medium hover:bg-black/15"
            style={{ borderColor: 'var(--border-subtle)', color: 'var(--text-primary)' }}
            title="Previous major event (Shortcut: [)"
          >
            <StepPrevIcon className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Prev Major</span>
          </button>

          <button
            type="button"
            onClick={onTogglePlay}
            className="inline-flex h-9 min-w-[92px] items-center justify-center gap-1.5 rounded px-3.5 text-xs font-semibold"
            style={{
              backgroundColor: 'var(--accent-gold)',
              color: theme === 'dark' ? '#120e07' : '#fffdf8',
            }}
            title="Play or pause timeline (Shortcut: Space)"
          >
            {playing ? <PauseIcon className="h-4 w-4" /> : <PlayIcon className="h-4 w-4" />}
            <span>{playing ? 'Pause' : 'Play'}</span>
          </button>

          <button
            type="button"
            onClick={onJumpNextMajor}
            className="inline-flex h-9 items-center gap-1.5 rounded border px-2.5 text-xs font-medium hover:bg-black/15"
            style={{ borderColor: 'var(--border-subtle)', color: 'var(--text-primary)' }}
            title="Next major event (Shortcut: ])"
          >
            <span className="hidden sm:inline">Next Major</span>
            <StepNextIcon className="h-3.5 w-3.5" />
          </button>
        </div>

        {/* Playback speed selector */}
        <div className="flex items-center gap-2">
          <span className="text-[11px] font-medium" style={{ color: 'var(--text-secondary)' }}>
            Speed (yrs/sec)
          </span>
          <div
            className="inline-flex rounded border p-0.5"
            style={{ borderColor: 'var(--border-subtle)', backgroundColor: 'var(--bg-ground)' }}
            role="group"
            aria-label="Playback speed"
          >
            {SPEEDS.map((s) => {
              const active = speed === s;
              return (
                <button
                  key={s}
                  type="button"
                  onClick={() => onChangeSpeed(s)}
                  aria-pressed={active}
                  className="h-7 rounded px-2.5 text-xs font-semibold tabular-nums transition-colors"
                  style={{
                    backgroundColor: active ? 'var(--accent-gold-bg)' : 'transparent',
                    color: active ? 'var(--accent-gold)' : 'var(--text-secondary)',
                  }}
                >
                  {s}x
                </button>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}
