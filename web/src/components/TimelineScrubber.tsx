import { memo, useMemo } from 'react';
import {
  getCategoryColor,
  type HistoricalAge,
  type HistoryEvent,
  type ThemeMode,
} from '../data/types';
import {
  BUFFER_STATUS_META,
  type BufferPlaybackStatus,
} from '../live/animationState';
import { PauseIcon, PlayIcon, StepNextIcon, StepPrevIcon } from './Icons';

export type PlaybackSpeed = 1 | 2 | 4 | 8 | 16 | 20;

export const PLAYBACK_SPEEDS: readonly PlaybackSpeed[] = [1, 2, 4, 8, 16, 20];

interface TimelineScrubberProps {
  currentYear: number;
  maxYear: number;
  playing: boolean;
  speed: PlaybackSpeed;
  theme: ThemeMode;
  majorEvents: HistoryEvent[];
  ages?: HistoricalAge[];
  selectedHouse: string | null;
  isLiveMode?: boolean;
  isAtLiveEdge?: boolean;
  followLive?: boolean;
  bufferStatus?: BufferPlaybackStatus;
  lagYears?: number;
  onChangeYear: (year: number) => void;
  onTogglePlay: () => void;
  onChangeSpeed: (speed: PlaybackSpeed) => void;
  onJumpPrevMajor: () => void;
  onJumpNextMajor: () => void;
  onFollowLive?: () => void;
}

const SPEEDS = PLAYBACK_SPEEDS;

export const TimelineScrubber = memo(function TimelineScrubber({
  currentYear,
  maxYear,
  playing,
  speed,
  theme,
  majorEvents,
  ages = [],
  selectedHouse,
  isLiveMode = false,
  isAtLiveEdge = false,
  followLive = false,
  bufferStatus,
  lagYears = 0,
  onChangeYear,
  onTogglePlay,
  onChangeSpeed,
  onJumpPrevMajor,
  onJumpNextMajor,
  onFollowLive,
}: TimelineScrubberProps) {
  const statusMeta = bufferStatus ? BUFFER_STATUS_META[bufferStatus] : null;
  const activeAge = useMemo(() => {
    if (ages.length === 0) return null;
    const yr = Math.round(currentYear);
    return (
      ages.find((a) => yr >= a.startYear && yr <= a.endYear) ??
      ages[ages.length - 1]
    );
  }, [ages, currentYear]);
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
      {/* Dynamic Ages Segmented Era Bar (click any era to jump to its start) */}
      {ages.length > 0 && (
        <div
          className="mx-1 flex h-6 overflow-hidden rounded border"
          style={{
            borderColor: 'var(--border-subtle)',
            backgroundColor: 'var(--bg-ground)',
          }}
          role="navigation"
          aria-label="Dynamic historical ages"
        >
          {ages.map((age) => {
            const span = Math.max(1, age.endYear - age.startYear);
            const widthPct = (span / Math.max(1, maxYear)) * 100;
            const isActive = activeAge?.index === age.index;
            return (
              <button
                key={age.index}
                type="button"
                onClick={() => onChangeYear(age.startYear)}
                title={`Era ${age.roman}: ${age.name} (Yr ${age.startYear.toLocaleString()}–${age.endYear.toLocaleString()}) — ${age.summary}`}
                className="relative flex h-full items-center justify-center overflow-hidden border-r px-1.5 text-[10px] transition-opacity last:border-r-0 hover:opacity-100"
                style={{
                  width: `${widthPct}%`,
                  borderColor: 'var(--border-subtle)',
                  backgroundColor: isActive
                    ? `${age.color}${theme === 'dark' ? '38' : '2e'}`
                    : `${age.color}${theme === 'dark' ? '18' : '14'}`,
                  color: isActive ? 'var(--text-primary)' : 'var(--text-secondary)',
                  opacity: isActive ? 1 : 0.78,
                  boxShadow: isActive ? `inset 0 -2px 0 ${age.color}` : undefined,
                }}
              >
                {widthPct >= 7.5 && (
                  <span className="truncate font-atlas font-semibold tracking-tight">
                    {widthPct >= 14 ? `${age.roman}. ${age.name}` : age.roman}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      )}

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
        {isLiveMode && (
          <span
            className="inline-flex shrink-0 items-center gap-1 rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide"
            style={{
              borderColor: isAtLiveEdge ? '#22c55e' : 'var(--border-subtle)',
              color: isAtLiveEdge ? '#22c55e' : 'var(--text-secondary)',
            }}
            title={
              isAtLiveEdge
                ? 'Playhead is at the live simulation edge'
                : `Reviewing buffered history (${Math.round(lagYears)} years behind backend)`
            }
          >
            <span
              className="h-1.5 w-1.5 rounded-full"
              style={{ backgroundColor: isAtLiveEdge ? '#22c55e' : '#38bdf8' }}
            />
            {isAtLiveEdge ? 'Live Edge' : `-${Math.round(lagYears)}y`}
          </span>
        )}
      </div>

      {/* Transport controls row (Animation Playhead Controls) */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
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
            className="inline-flex h-9 min-w-[116px] items-center justify-center gap-1.5 rounded px-3.5 text-xs font-semibold"
            style={{
              backgroundColor: 'var(--accent-gold)',
              color: theme === 'dark' ? '#120e07' : '#fffdf8',
            }}
            title={
              isLiveMode
                ? 'Pause or resume frontend animation only — backend simulation keeps running (Shortcut: Space)'
                : 'Play or pause timeline (Shortcut: Space)'
            }
          >
            {playing ? <PauseIcon className="h-4 w-4" /> : <PlayIcon className="h-4 w-4" />}
            <span>
              {isLiveMode
                ? playing
                  ? 'Pause Animation'
                  : 'Resume Animation'
                : playing
                  ? 'Pause'
                  : 'Play'}
            </span>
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

          {isLiveMode && onFollowLive && (
            <button
              type="button"
              onClick={onFollowLive}
              className="inline-flex h-9 items-center gap-1.5 rounded border px-3 text-xs font-semibold transition-colors"
              style={{
                borderColor: followLive && isAtLiveEdge ? '#22c55e' : 'var(--accent-teal)',
                backgroundColor:
                  followLive && isAtLiveEdge ? 'rgba(34, 197, 94, 0.12)' : 'transparent',
                color: followLive && isAtLiveEdge ? '#22c55e' : 'var(--accent-teal)',
              }}
              aria-pressed={followLive && isAtLiveEdge}
              title="Snap displayYear to the latest backend year and follow incoming live ticks"
            >
              <span
                className="h-2 w-2 rounded-full"
                style={{
                  backgroundColor: followLive && isAtLiveEdge ? '#22c55e' : 'var(--accent-teal)',
                }}
              />
              <span>
                {followLive && isAtLiveEdge
                  ? 'Following Live'
                  : lagYears >= 1.5
                    ? `Follow Live (-${Math.round(lagYears)}y)`
                    : 'Follow Live'}
              </span>
            </button>
          )}

          {isLiveMode && statusMeta && (
            <span
              className="inline-flex h-9 items-center gap-1.5 rounded border px-2.5 text-[11px] font-medium"
              style={{
                borderColor: 'var(--border-subtle)',
                backgroundColor: 'var(--bg-ground)',
                color: 'var(--text-primary)',
              }}
              title={statusMeta.description}
              role="status"
            >
              <span
                className="h-2 w-2 shrink-0 rounded-full"
                style={{ backgroundColor: statusMeta.dotColor }}
              />
              <span>{statusMeta.label}</span>
            </span>
          )}
        </div>

        {/* Active Dynamic Age Pill */}
        {activeAge && (
          <div
            className="inline-flex max-w-full items-center gap-2 rounded border px-2.5 py-1 text-xs"
            style={{
              borderColor: 'var(--border-subtle)',
              backgroundColor: 'var(--bg-elevated)',
              color: 'var(--text-primary)',
            }}
            title={activeAge.summary}
          >
            <span
              className="h-2.5 w-2.5 shrink-0 rounded-full"
              style={{ backgroundColor: activeAge.color }}
            />
            <span className="font-atlas font-bold truncate">
              Era {activeAge.roman} · {activeAge.name}
            </span>
            <span className="hidden text-[11px] tabular-nums md:inline" style={{ color: 'var(--text-secondary)' }}>
              (Yr {activeAge.startYear.toLocaleString()}–{activeAge.endYear.toLocaleString()})
            </span>
          </div>
        )}

        {/* Animation speed selector (frontend controller only) */}
        <div className="flex items-center gap-2">
          <span className="text-[11px] font-medium" style={{ color: 'var(--text-secondary)' }}>
            Anim Speed
          </span>
          <div
            className="inline-flex rounded border p-0.5"
            style={{ borderColor: 'var(--border-subtle)', backgroundColor: 'var(--bg-ground)' }}
            role="group"
            aria-label="Animation speed"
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
});
