import { useMemo } from 'react';
import { findLastEventIndexAtYear } from '../data/timelineIndex';
import {
  ALL_EVENT_CATEGORIES,
  getCategoryColor,
  type EventCategory,
  type HistoryEvent,
  type HouseInfo,
  type ThemeMode,
} from '../data/types';

interface ChroniclePanelProps {
  events: HistoryEvent[];
  houses: HouseInfo[];
  currentYear: number;
  theme: ThemeMode;
  activeCategories: Set<EventCategory>;
  minImpact: number;
  selectedHouse: string | null;
  onToggleCategory: (cat: EventCategory) => void;
  onChangeMinImpact: (impact: number) => void;
  onSelectHouse: (house: string | null) => void;
  onSelectEvent: (event: HistoryEvent) => void;
  onResetFilters: () => void;
}

const CATEGORY_LABELS: Record<EventCategory, string> = {
  CATASTROPHE: 'Catastrophe',
  WAR: 'War',
  DISCOVERY: 'Discovery',
  DECISION: 'Decision',
  SUCCESSION: 'Succession',
};

export function ChroniclePanel({
  events,
  houses,
  currentYear,
  theme,
  activeCategories,
  minImpact,
  selectedHouse,
  onToggleCategory,
  onChangeMinImpact,
  onSelectHouse,
  onSelectEvent,
  onResetFilters,
}: ChroniclePanelProps) {
  const { visibleEvents, totalMatching } = useMemo(() => {
    const endIdx = findLastEventIndexAtYear(events, currentYear);
    if (endIdx < 0) return { visibleEvents: [] as HistoryEvent[], totalMatching: 0 };

    const collected: HistoryEvent[] = [];
    let count = 0;
    for (let i = endIdx; i >= 0; i--) {
      const ev = events[i];
      if (ev.impactScore < minImpact) continue;
      if (!activeCategories.has(ev.category)) continue;
      if (selectedHouse && ev.houseHint !== selectedHouse) continue;
      count++;
      if (collected.length < 140) {
        collected.push(ev);
      }
    }
    return { visibleEvents: collected, totalMatching: count };
  }, [events, currentYear, minImpact, activeCategories, selectedHouse]);

  return (
    <aside
      className="flex h-full flex-col border-l"
      style={{
        backgroundColor: 'var(--bg-panel)',
        borderColor: 'var(--border-subtle)',
      }}
      aria-label="Chronicle feed and story filters"
    >
      {/* Filters Header */}
      <div className="space-y-3 border-b p-4" style={{ borderColor: 'var(--border-subtle)' }}>
        <div className="flex items-baseline justify-between gap-2">
          <h2 className="font-atlas text-sm font-bold tracking-wide">CHRONICLE FEED</h2>
          <span className="text-[11px] tabular-nums" style={{ color: 'var(--text-secondary)' }}>
            {totalMatching.toLocaleString()} events to Yr {Math.round(currentYear).toLocaleString()}
          </span>
        </div>

        {/* Category filter toggles */}
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter by event category">
          {ALL_EVENT_CATEGORIES.map((cat) => {
            const active = activeCategories.has(cat);
            const color = getCategoryColor(cat, theme);
            return (
              <button
                key={cat}
                type="button"
                onClick={() => onToggleCategory(cat)}
                aria-pressed={active}
                className="inline-flex items-center gap-1.5 rounded border px-2 py-1 text-[11px] font-medium transition-colors"
                style={{
                  borderColor: active ? color : 'var(--border-subtle)',
                  backgroundColor: active ? 'var(--bg-elevated)' : 'transparent',
                  color: active ? 'var(--text-primary)' : 'var(--text-muted)',
                }}
              >
                <span
                  className="h-2 w-2 rounded-full"
                  style={{ backgroundColor: color, opacity: active ? 1 : 0.35 }}
                />
                {CATEGORY_LABELS[cat]}
              </button>
            );
          })}
        </div>

        {/* Minimum Impact & Lineage Filter */}
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-1">
          <div>
            <div className="mb-1 flex items-center justify-between text-[11px]">
              <label htmlFor="impact-filter" style={{ color: 'var(--text-secondary)' }}>
                Minimum Impact Score
              </label>
              <span className="font-semibold tabular-nums" style={{ color: 'var(--accent-gold)' }}>
                {minImpact} / 10
              </span>
            </div>
            <input
              id="impact-filter"
              type="range"
              min={1}
              max={10}
              step={1}
              value={minImpact}
              onChange={(e) => onChangeMinImpact(Number(e.target.value))}
              className="w-full accent-[var(--accent-gold)]"
            />
          </div>

          <div>
            <div className="mb-1 flex items-center justify-between text-[11px]">
              <label htmlFor="lineage-filter" style={{ color: 'var(--text-secondary)' }}>
                Lineage Filter (House)
              </label>
              {selectedHouse && (
                <button
                  type="button"
                  onClick={() => onSelectHouse(null)}
                  className="text-[11px] font-semibold underline"
                  style={{ color: 'var(--accent-gold)' }}
                >
                  Clear
                </button>
              )}
            </div>
            <select
              id="lineage-filter"
              value={selectedHouse ?? ''}
              onChange={(e) => onSelectHouse(e.target.value || null)}
              className="h-9 w-full rounded border px-2.5 text-xs"
              style={{
                backgroundColor: 'var(--bg-elevated)',
                borderColor: selectedHouse ? 'var(--accent-gold)' : 'var(--border-subtle)',
                color: 'var(--text-primary)',
              }}
            >
              <option value="">All Houses ({houses.length})</option>
              {houses.map((h) => (
                <option key={h.name} value={h.name}>
                  House {h.name}
                  {h.dragonbound ? ' [Dragonbound]' : ''} (Yr {h.firstYear} to {h.lastYear})
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {/* Synchronized Event List */}
      <div className="atlas-scroll flex-1 overflow-y-auto p-3">
        {visibleEvents.length === 0 ? (
          <div
            className="rounded border p-4 text-center text-xs"
            style={{
              borderColor: 'var(--border-subtle)',
              backgroundColor: 'var(--bg-elevated)',
              color: 'var(--text-secondary)',
            }}
          >
            <p className="font-medium" style={{ color: 'var(--text-primary)' }}>
              No chronicle entries match up to Year {Math.round(currentYear).toLocaleString()}.
            </p>
            <p className="mt-1">
              Advance the timeline, lower the minimum impact score, or clear the house filter.
            </p>
            <button
              type="button"
              onClick={onResetFilters}
              className="mt-3 rounded border px-3 py-1.5 text-xs font-semibold"
              style={{
                borderColor: 'var(--accent-gold)',
                color: 'var(--accent-gold)',
              }}
            >
              Reset Filters
            </button>
          </div>
        ) : (
          <ul className="space-y-2">
            {visibleEvents.map((ev) => {
              const catColor = getCategoryColor(ev.category, theme);
              const isRecent = Math.abs(ev.year - currentYear) <= 15;
              return (
                <li key={ev.id}>
                  <button
                    type="button"
                    onClick={() => onSelectEvent(ev)}
                    className="w-full rounded border p-2.5 text-left transition-colors hover:brightness-110"
                    style={{
                      backgroundColor: isRecent ? 'var(--bg-elevated)' : 'transparent',
                      borderColor: isRecent ? catColor : 'var(--border-subtle)',
                    }}
                  >
                    <div className="flex items-center justify-between gap-2 text-[11px]">
                      <div className="flex items-center gap-2">
                        <span className="font-atlas font-bold tabular-nums" style={{ color: 'var(--text-primary)' }}>
                          Yr {ev.year.toLocaleString()}
                        </span>
                        <span
                          className="rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase"
                          style={{
                            color: catColor,
                            backgroundColor: 'var(--bg-ground)',
                          }}
                        >
                          {CATEGORY_LABELS[ev.category]}
                        </span>
                      </div>
                      <span
                        className="font-semibold tabular-nums"
                        style={{
                          color: ev.impactScore >= 9 ? 'var(--accent-gold)' : 'var(--text-secondary)',
                        }}
                      >
                        Impact {ev.impactScore}
                      </span>
                    </div>
                    <p className="mt-1.5 text-xs leading-relaxed" style={{ color: 'var(--text-primary)' }}>
                      {ev.summary}
                    </p>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </aside>
  );
}
