import { useMemo, useState } from 'react';
import { aliveIn } from '../data/dnd';
import type { NotableInfo } from '../data/types';

interface NotablesDrawerProps {
  notables: NotableInfo[];
  currentYear: number;
  selectedId: number | null;
  onOpen: (id: number) => void;
}

const selectCls = 'h-8 min-w-0 flex-1 rounded border px-1.5 text-xs';
const selectStyle = {
  backgroundColor: 'var(--bg-elevated)',
  borderColor: 'var(--border-subtle)',
  color: 'var(--text-primary)',
};

export function NotablesDrawer({ notables, currentYear, selectedId, onOpen }: NotablesDrawerProps) {
  const [status, setStatus] = useState<'all' | 'alive'>('all');
  const [cls, setCls] = useState('');
  const [house, setHouse] = useState('');
  const [ambitionFilter, setAmbitionFilter] = useState('');
  const [psychFilter, setPsychFilter] = useState('');
  const [sort, setSort] = useState<'renown' | 'level'>('renown');

  const classes = useMemo(() => [...new Set(notables.map((n) => n.cls))].sort(), [notables]);
  const houses = useMemo(() => [...new Set(notables.map((n) => n.house))].sort(), [notables]);
  const ambitions = useMemo(
    () => [...new Set(notables.map((n) => n.ambition?.label).filter((v): v is string => Boolean(v)))].sort(),
    [notables],
  );
  const psychOptions = useMemo(() => {
    const s = new Set<string>();
    for (const n of notables) {
      for (const fl of n.flaws ?? []) s.add(fl.label);
      for (const pt of n.personalityTraits ?? []) s.add(pt.label);
    }
    return [...s].sort();
  }, [notables]);
  const maxRenown = useMemo(() => Math.max(1, ...notables.map((n) => n.renown)), [notables]);

  const rows = useMemo(() => {
    const out = notables.filter(
      (n) =>
        (!cls || n.cls === cls) &&
        (!house || n.house === house) &&
        (!ambitionFilter || n.ambition?.label === ambitionFilter) &&
        (!psychFilter ||
          (n.flaws ?? []).some((f) => f.label === psychFilter) ||
          (n.personalityTraits ?? []).some((p) => p.label === psychFilter)) &&
        (status === 'all' || aliveIn(n, currentYear)),
    );
    out.sort((a, b) => (sort === 'level' ? b.level - a.level || b.renown - a.renown : b.renown - a.renown));
    return out;
  }, [notables, cls, house, ambitionFilter, psychFilter, status, sort, currentYear]);

  return (
    <aside
      className="atlas-scroll flex h-full flex-col overflow-hidden border-l"
      style={{ backgroundColor: 'var(--bg-panel)', borderColor: 'var(--border-strong)' }}
      aria-label="Notable people"
    >
      <div className="space-y-2 border-b p-3" style={{ borderColor: 'var(--border-subtle)' }}>
        <div className="flex items-baseline justify-between">
          <h2 className="font-atlas text-sm font-bold tracking-wider" style={{ color: 'var(--accent-gold)' }}>
            NOTABLES
          </h2>
          <span className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
            {rows.length} of {notables.length} important people
          </span>
        </div>
        <div className="flex gap-1.5">
          <select aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value as 'all' | 'alive')} className={selectCls} style={selectStyle}>
            <option value="all">All eras</option>
            <option value="alive">Alive in Yr {currentYear}</option>
          </select>
          <select aria-label="Class" value={cls} onChange={(e) => setCls(e.target.value)} className={selectCls} style={selectStyle}>
            <option value="">Any class</option>
            {classes.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </div>
        <div className="flex gap-1.5">
          <select aria-label="House" value={house} onChange={(e) => setHouse(e.target.value)} className={selectCls} style={selectStyle}>
            <option value="">Any house</option>
            {houses.map((h) => (
              <option key={h}>{h}</option>
            ))}
          </select>
          <select aria-label="Sort" value={sort} onChange={(e) => setSort(e.target.value as 'renown' | 'level')} className={selectCls} style={selectStyle}>
            <option value="renown">Sort: renown</option>
            <option value="level">Sort: level</option>
          </select>
        </div>
        {(ambitions.length > 0 || psychOptions.length > 0) && (
          <div className="flex gap-1.5">
            <select aria-label="Ambition" value={ambitionFilter} onChange={(e) => setAmbitionFilter(e.target.value)} className={selectCls} style={selectStyle}>
              <option value="">Any ambition</option>
              {ambitions.map((a) => (
                <option key={a}>{a}</option>
              ))}
            </select>
            <select aria-label="Trait or Complex" value={psychFilter} onChange={(e) => setPsychFilter(e.target.value)} className={selectCls} style={selectStyle}>
              <option value="">Any trait / complex</option>
              {psychOptions.map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
          </div>
        )}
      </div>

      <ul className="atlas-scroll min-h-0 flex-1 space-y-1.5 overflow-y-auto p-2.5">
        {rows.map((n) => {
          const alive = aliveIn(n, currentYear);
          const active = n.id === selectedId;
          return (
            <li key={n.id}>
              <button
                type="button"
                onClick={() => onOpen(n.id)}
                aria-current={active}
                className="w-full rounded border p-2.5 text-left transition-colors"
                style={{
                  backgroundColor: active ? 'var(--accent-gold-bg)' : 'var(--bg-elevated)',
                  borderColor: active ? 'var(--accent-gold)' : 'var(--border-subtle)',
                }}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-[13px] font-semibold">
                    {n.name}
                    {n.epithet && (
                      <span className="ml-1 text-[11px] font-normal italic" style={{ color: 'var(--text-secondary)' }}>
                        &ldquo;{n.epithet}&rdquo;
                      </span>
                    )}
                  </span>
                  <span
                    className="shrink-0 rounded px-1.5 py-px text-[10px] font-semibold"
                    style={{
                      color: alive ? 'var(--accent-teal)' : 'var(--text-muted)',
                      border: `1px solid ${alive ? 'var(--accent-teal)' : 'var(--border-strong)'}`,
                    }}
                  >
                    {alive ? 'Alive' : n.deathYear !== null && currentYear > n.deathYear ? `† ${n.deathYear}` : `b. ${n.birthYear}`}
                  </span>
                </div>
                <div className="mt-0.5 truncate text-[11px]" style={{ color: 'var(--text-secondary)' }}>
                  {n.title}
                </div>
                <div className="mt-1 flex items-center justify-between gap-2 text-[11px]">
                  <span style={{ color: 'var(--accent-gold)' }}>
                    Lv {n.level} {n.cls}
                    {n.subclass ? ` · ${n.subclass}` : ''}
                  </span>
                  <span className="shrink-0 tabular-nums" style={{ color: 'var(--text-muted)' }}>
                    {Math.round(n.renown)}
                  </span>
                </div>
                <div className="mt-1 h-1 overflow-hidden rounded-full" style={{ backgroundColor: 'var(--border-subtle)' }} aria-hidden="true">
                  <div className="h-full rounded-full" style={{ width: `${Math.max(4, (n.renown / maxRenown) * 100)}%`, backgroundColor: 'var(--accent-gold)' }} />
                </div>
                {(n.ambition || (n.flaws && n.flaws.length > 0) || (n.personalityTraits && n.personalityTraits.length > 0)) && (
                  <div className="mt-1.5 flex flex-wrap items-center gap-1">
                    {n.ambition && (
                      <span
                        className="rounded border px-1 py-px text-[9px] font-semibold"
                        style={{ borderColor: 'var(--accent-gold)', color: 'var(--accent-gold)' }}
                      >
                        {n.ambition.label} {Math.round(n.ambition.progress)}%
                      </span>
                    )}
                    {(n.flaws ?? []).slice(0, 2).map((fl) => (
                      <span
                        key={fl.id}
                        className="rounded border px-1 py-px text-[9px] font-semibold"
                        style={{
                          borderColor: fl.category === 'COMPLEX' ? 'var(--accent-violet)' : 'var(--accent-crimson)',
                          color: fl.category === 'COMPLEX' ? 'var(--accent-violet)' : 'var(--accent-crimson)',
                        }}
                      >
                        {fl.label}
                      </span>
                    ))}
                    {(n.personalityTraits ?? []).slice(0, 2).map((pt) => (
                      <span
                        key={pt.id}
                        className="rounded border px-1 py-px text-[9px]"
                        style={{ borderColor: 'var(--border-strong)', color: 'var(--text-secondary)' }}
                      >
                        {pt.label}
                      </span>
                    ))}
                  </div>
                )}
              </button>
            </li>
          );
        })}
        {rows.length === 0 && (
          <li className="p-4 text-center text-xs" style={{ color: 'var(--text-muted)' }}>
            {notables.length === 0
              ? 'No notable people in this dataset. Import a newer .db or .json export to see them.'
              : 'Nobody matches these filters.'}
          </li>
        )}
      </ul>
    </aside>
  );
}
