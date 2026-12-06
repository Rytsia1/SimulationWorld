import { memo, useMemo, useState } from 'react';
import { findLastEventIndexAtYear } from '../data/timelineIndex';
import {
  ALL_EVENT_CATEGORIES,
  getCategoryColor,
  type EventCategory,
  type HistoricalAge,
  type HistoryEvent,
  type HouseInfo,
  type ThemeMode,
} from '../data/types';

interface ChroniclePanelProps {
  events: HistoryEvent[];
  houses: HouseInfo[];
  ages?: HistoricalAge[];
  currentYear: number;
  theme: ThemeMode;
  activeCategories: Set<EventCategory>;
  minImpact: number;
  selectedHouse: string | null;
  onToggleCategory: (cat: EventCategory) => void;
  onChangeMinImpact: (impact: number) => void;
  onSelectHouse: (house: string | null) => void;
  onSelectEvent: (event: HistoryEvent) => void;
  onJumpYear?: (year: number) => void;
  onResetFilters: () => void;
}

const CATEGORY_LABELS: Record<EventCategory, string> = {
  CATASTROPHE: 'Catastrophe',
  WAR: 'War',
  DISCOVERY: 'Discovery',
  DECISION: 'Decision',
  SUCCESSION: 'Succession',
};

export const ChroniclePanel = memo(function ChroniclePanel({
  events,
  houses,
  ages = [],
  currentYear,
  theme,
  activeCategories,
  minImpact,
  selectedHouse,
  onToggleCategory,
  onChangeMinImpact,
  onSelectHouse,
  onSelectEvent,
  onJumpYear,
  onResetFilters,
}: ChroniclePanelProps) {
  const [inspectedEventId, setInspectedEventId] = useState<number | null>(null);
  const [epochExpanded, setEpochExpanded] = useState<boolean>(true);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [displayLimit, setDisplayLimit] = useState<number>(150);

  const activeAge = useMemo(() => {
    if (!ages.length) return null;
    const yr = Math.round(currentYear);
    return ages.find((a) => yr >= a.startYear && yr <= a.endYear) ?? ages[ages.length - 1];
  }, [ages, currentYear]);

  const { eventById, childrenById } = useMemo(() => {
    const byId = new Map<number, HistoryEvent>();
    const kids = new Map<number, HistoryEvent[]>();
    for (const ev of events) {
      byId.set(ev.id, ev);
      if (ev.causeEventId !== undefined && ev.causeEventId !== null) {
        const arr = kids.get(ev.causeEventId);
        if (arr) {
          arr.push(ev);
        } else {
          kids.set(ev.causeEventId, [ev]);
        }
      }
    }
    return { eventById: byId, childrenById: kids };
  }, [events]);

  const activeChain = useMemo(() => {
    if (inspectedEventId === null) return null;
    const target = eventById.get(inspectedEventId);
    if (!target) return null;
    const ancestors: HistoryEvent[] = [];
    const seen = new Set<number>();
    let cur: HistoryEvent | undefined = target;
    while (cur && !seen.has(cur.id)) {
      seen.add(cur.id);
      ancestors.push(cur);
      cur = cur.causeEventId ? eventById.get(cur.causeEventId) : undefined;
    }
    ancestors.reverse();
    const directChildren = (childrenById.get(target.id) ?? []).slice(0, 8);
    return { target, ancestors, directChildren };
  }, [inspectedEventId, eventById, childrenById]);

  const { visibleEvents, totalMatching } = useMemo(() => {
    const endIdx = findLastEventIndexAtYear(events, currentYear);
    if (endIdx < 0) return { visibleEvents: [] as HistoryEvent[], totalMatching: 0 };

    const q = searchQuery.trim().toLowerCase();
    const collected: HistoryEvent[] = [];
    let count = 0;
    for (let i = endIdx; i >= 0; i--) {
      const ev = events[i];
      if (ev.impactScore < minImpact) continue;
      if (!activeCategories.has(ev.category)) continue;
      if (selectedHouse && ev.houseHint !== selectedHouse) continue;
      if (
        q &&
        !ev.summary.toLowerCase().includes(q) &&
        !ev.eventType.toLowerCase().includes(q) &&
        !(ev.houseHint && ev.houseHint.toLowerCase().includes(q)) &&
        !String(ev.year).includes(q)
      ) {
        continue;
      }
      count++;
      if (collected.length < displayLimit) {
        collected.push(ev);
      }
    }
    return { visibleEvents: collected, totalMatching: count };
  }, [events, currentYear, minImpact, activeCategories, selectedHouse, searchQuery, displayLimit]);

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
            {totalMatching.toLocaleString()} / {events.length.toLocaleString()} saved
          </span>
        </div>

        <input
          type="search"
          value={searchQuery}
          onChange={(e) => {
            setSearchQuery(e.target.value);
            setDisplayLimit(150);
          }}
          placeholder="Search all chronicles (city, house, event, year)..."
          aria-label="Search chronicle events"
          className="h-8 w-full rounded border px-2.5 text-xs outline-none"
          style={{
            backgroundColor: 'var(--bg-elevated)',
            borderColor: searchQuery.trim() ? 'var(--accent-gold)' : 'var(--border-subtle)',
            color: 'var(--text-primary)',
          }}
        />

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
            <div className="mt-1 flex flex-wrap gap-1">
              {[
                { label: 'All (4+)', val: 4 },
                { label: 'Notable (6+)', val: 6 },
                { label: 'Turning Points (7+)', val: 7 },
                { label: 'Historic (9+)', val: 9 },
              ].map((preset) => (
                <button
                  key={preset.val}
                  type="button"
                  onClick={() => onChangeMinImpact(preset.val)}
                  className="rounded border px-1.5 py-0.5 text-[10px] font-medium transition-colors"
                  style={{
                    borderColor: minImpact === preset.val ? 'var(--accent-gold)' : 'var(--border-subtle)',
                    backgroundColor: minImpact === preset.val ? 'var(--accent-gold-bg)' : 'transparent',
                    color: minImpact === preset.val ? 'var(--accent-gold)' : 'var(--text-muted)',
                  }}
                >
                  {preset.label}
                </button>
              ))}
            </div>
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

      {/* Active Epoch Summary Banner */}
      {activeAge && (
        <div
          className="border-b px-4 py-2.5 text-xs"
          style={{
            backgroundColor: `${activeAge.color}${theme === 'dark' ? '14' : '10'}`,
            borderColor: 'var(--border-subtle)',
          }}
        >
          <button
            type="button"
            onClick={() => setEpochExpanded((v) => !v)}
            className="flex w-full items-center justify-between gap-2 text-left"
          >
            <div className="min-w-0">
              <span
                className="font-atlas text-[10px] font-bold uppercase tracking-wider"
                style={{ color: activeAge.color }}
              >
                ERA {activeAge.roman} · YR {activeAge.startYear.toLocaleString()}–{activeAge.endYear.toLocaleString()}
              </span>
              <div className="truncate font-atlas text-xs font-bold" style={{ color: 'var(--text-primary)' }}>
                {activeAge.name}
              </div>
            </div>
            <span className="shrink-0 text-[10px]" style={{ color: 'var(--text-muted)' }}>
              {epochExpanded ? 'Hide' : 'Summary'}
            </span>
          </button>
          {epochExpanded && (
            <div className="mt-2 space-y-2">
              <p className="text-[11px] leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                {activeAge.narrative || activeAge.summary}
              </p>
              {activeAge.stats && (
                <div className="flex flex-wrap gap-1.5 text-[10px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
                  <span className="rounded border px-1.5 py-0.5" style={{ borderColor: 'var(--border-subtle)' }}>
                    Wars {activeAge.stats.wars}
                  </span>
                  <span className="rounded border px-1.5 py-0.5" style={{ borderColor: 'var(--border-subtle)' }}>
                    Battles {activeAge.stats.battles}
                  </span>
                  <span className="rounded border px-1.5 py-0.5" style={{ borderColor: 'var(--border-subtle)' }}>
                    Discoveries {activeAge.stats.discoveries}
                  </span>
                  <span className="rounded border px-1.5 py-0.5" style={{ borderColor: 'var(--border-subtle)' }}>
                    Disasters {activeAge.stats.disasters}
                  </span>
                </div>
              )}
              {activeAge.highlights && activeAge.highlights.length > 0 && (
                <div className="space-y-1">
                  {activeAge.highlights.slice(0, 3).map((hl) => (
                    <button
                      key={hl.id}
                      type="button"
                      onClick={() => {
                        const matched = eventById.get(hl.id);
                        if (matched) {
                          onSelectEvent(matched);
                          setInspectedEventId(matched.id);
                        } else if (onJumpYear) {
                          onJumpYear(hl.year);
                        }
                      }}
                      className="block w-full truncate rounded border px-2 py-1 text-left text-[10px] transition-colors hover:bg-black/10"
                      style={{ borderColor: 'var(--border-subtle)', color: 'var(--text-secondary)' }}
                      title={hl.summary}
                    >
                      <span className="font-semibold tabular-nums" style={{ color: 'var(--accent-gold)' }}>
                        Y{hl.year}
                      </span>{' '}
                      <span className="opacity-75">[{hl.impactScore}]</span> {hl.summary}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Interactive Causal Chain Explorer */}
      {activeChain && (
        <div
          className="border-b p-3 text-xs"
          style={{
            backgroundColor: 'var(--bg-elevated)',
            borderColor: 'var(--border-strong)',
          }}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="font-atlas text-[11px] font-bold tracking-wide" style={{ color: 'var(--accent-gold)' }}>
              CAUSAL CHAIN · EVENT #{activeChain.target.id}
            </span>
            <button
              type="button"
              onClick={() => setInspectedEventId(null)}
              className="rounded border px-1.5 py-0.5 text-[10px] hover:underline"
              style={{ borderColor: 'var(--border-subtle)', color: 'var(--text-secondary)' }}
            >
              Close
            </button>
          </div>
          <div className="mt-2 max-h-56 space-y-1.5 overflow-y-auto pr-1">
            {activeChain.ancestors.map((step, idx) => {
              const isTarget = step.id === activeChain.target.id;
              return (
                <button
                  key={step.id}
                  type="button"
                  onClick={() => {
                    onSelectEvent(step);
                    setInspectedEventId(step.id);
                  }}
                  className="w-full rounded border px-2 py-1.5 text-left transition-colors hover:brightness-110"
                  style={{
                    borderColor: isTarget ? 'var(--accent-gold)' : 'var(--border-subtle)',
                    backgroundColor: isTarget ? 'var(--bg-ground)' : 'transparent',
                  }}
                >
                  <div className="flex items-center justify-between gap-1 text-[10px]">
                    <span className="font-semibold" style={{ color: 'var(--text-primary)' }}>
                      {idx + 1}. Yr {step.year.toLocaleString()} · {step.eventType.replace(/_/g, ' ')}
                    </span>
                    <span style={{ color: isTarget ? 'var(--accent-gold)' : 'var(--text-secondary)' }}>
                      {idx === 0 ? 'ROOT' : (step.causeRelation?.replace(/_/g, ' ') ?? 'CAUSED BY')}
                    </span>
                  </div>
                  <p className="mt-0.5 line-clamp-2 text-[11px]" style={{ color: 'var(--text-secondary)' }}>
                    {step.summary}
                  </p>
                </button>
              );
            })}
            {activeChain.directChildren.length > 0 && (
              <div className="pt-1">
                <div className="mb-1 text-[10px] font-semibold uppercase" style={{ color: 'var(--text-secondary)' }}>
                  Triggered Consequences ({childrenById.get(activeChain.target.id)?.length ?? 0})
                </div>
                <div className="space-y-1 pl-2">
                  {activeChain.directChildren.map((child) => (
                    <button
                      key={child.id}
                      type="button"
                      onClick={() => {
                        onSelectEvent(child);
                        setInspectedEventId(child.id);
                      }}
                      className="w-full rounded border px-2 py-1 text-left transition-colors hover:brightness-110"
                      style={{ borderColor: 'var(--border-subtle)', backgroundColor: 'transparent' }}
                    >
                      <div className="flex items-center justify-between gap-1 text-[10px]">
                        <span className="font-semibold" style={{ color: 'var(--text-primary)' }}>
                          → Yr {child.year.toLocaleString()} · {child.eventType.replace(/_/g, ' ')}
                        </span>
                        <span style={{ color: 'var(--text-secondary)' }}>
                          {child.causeRelation?.replace(/_/g, ' ') ?? 'EFFECT'}
                        </span>
                      </div>
                      <p className="mt-0.5 line-clamp-1 text-[10.5px]" style={{ color: 'var(--text-secondary)' }}>
                        {child.summary}
                      </p>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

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
              const childCount = childrenById.get(ev.id)?.length ?? 0;
              const hasCausality = Boolean(ev.causeEventId) || childCount > 0;
              return (
                <li key={ev.id}>
                  <div
                    className="w-full rounded border p-2.5 text-left transition-colors"
                    style={{
                      backgroundColor: isRecent ? 'var(--bg-elevated)' : 'transparent',
                      borderColor:
                        inspectedEventId === ev.id
                          ? 'var(--accent-gold)'
                          : isRecent
                            ? catColor
                            : 'var(--border-subtle)',
                    }}
                  >
                    <button
                      type="button"
                      onClick={() => onSelectEvent(ev)}
                      className="w-full text-left hover:brightness-110"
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
                    {hasCausality && (
                      <div className="mt-1.5 flex flex-wrap items-center justify-between gap-1.5 border-t pt-1.5 text-[10px]" style={{ borderColor: 'var(--border-subtle)' }}>
                        <div className="flex flex-wrap items-center gap-1.5" style={{ color: 'var(--text-secondary)' }}>
                          {ev.causeEventId && (
                            <span>
                              ← {(ev.causeRelation ?? 'CAUSED_BY').replace(/_/g, ' ')} #{ev.causeEventId}
                            </span>
                          )}
                          {childCount > 0 && (
                            <span style={{ color: 'var(--accent-teal)' }}>
                              → {childCount} consequence{childCount === 1 ? '' : 's'}
                            </span>
                          )}
                        </div>
                        <button
                          type="button"
                          onClick={() => setInspectedEventId(inspectedEventId === ev.id ? null : ev.id)}
                          className="rounded border px-1.5 py-0.5 text-[10px] font-semibold hover:underline"
                          style={{
                            borderColor: 'var(--accent-gold)',
                            color: 'var(--accent-gold)',
                          }}
                        >
                          {inspectedEventId === ev.id ? 'Hide Chain' : 'Trace Chain'}
                        </button>
                      </div>
                    )}
                  </div>
                </li>
              );
            })}
            {totalMatching > visibleEvents.length && (
              <li className="flex flex-wrap items-center justify-center gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setDisplayLimit((n) => n + 150)}
                  className="rounded border px-3 py-1.5 text-xs font-semibold hover:bg-black/10"
                  style={{ borderColor: 'var(--border-strong)', color: 'var(--accent-gold)' }}
                >
                  Load 150 Older ({(totalMatching - visibleEvents.length).toLocaleString()} remaining)
                </button>
                {totalMatching - visibleEvents.length <= 1000 && (
                  <button
                    type="button"
                    onClick={() => setDisplayLimit(totalMatching)}
                    className="rounded border px-2.5 py-1.5 text-xs font-medium hover:bg-black/10"
                    style={{ borderColor: 'var(--border-subtle)', color: 'var(--text-secondary)' }}
                  >
                    Show All
                  </button>
                )}
              </li>
            )}
          </ul>
        )}
      </div>
    </aside>
  );
});
