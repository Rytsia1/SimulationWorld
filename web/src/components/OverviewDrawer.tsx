import { Fragment, useEffect, useMemo, useRef, useState } from 'react';
import { frameAt, racePopulationAt, racePopulationSeries, realmRows, relationsFor, type RealmRow } from '../data/overview';
import type { FactionInfo, PlanarLordInfo, SimulationDataset, ThemeMode, WarInfo } from '../data/types';
import { PixelIcon, PixelPortrait, type BadgeId, type PortraitId } from './PixelPortrait';

interface OverviewDrawerProps {
  dataset: SimulationDataset;
  currentYear: number;
  maxYear: number;
  theme: ThemeMode;
  notableIds: Set<number>;
  selectedHouse: string | null;
  onSelectHouse: (name: string | null) => void;
  onOpenPerson: (id: number) => void;
  onSelectSettlement: (id: number) => void;
  onSeekYear: (year: number) => void;
}

const TABS = [
  'Peoples',
  'Realms',
  'Great Wonders',
  'Landmarks & Scars',
  'Houses',
  'Culture & Faith',
  'Guilds & Orders',
  'Corsairs & Mercs',
  'Arcane & Lore',
  'Planar Realms',
  'Night & Wilds',
  'History & Memory',
  'Councils & Treaties',
  'Wars & Diplomacy',
] as const;
type Tab = (typeof TABS)[number];
/** Pixel badge shown before a tab's name. */
const TAB_BADGE: Partial<Record<Tab, BadgeId>> = { 'Great Wonders': 'relic', 'Night & Wilds': 'moon', 'Councils & Treaties': 'scale' };
/** Portrait for a planar lord: an archangel who has fallen is shown as a devil. */
const lordPortrait = (l: PlanarLordInfo): PortraitId =>
  l.plane === 'NINE_HELLS' ? 'devil' : l.plane === 'THE_ABYSS' ? 'demon' : l.status === 'FALLEN' ? 'devil' : 'angel';

const RACE_COLORS: Record<string, string> = {
  Human: '#d4a24c', Elf: '#48b39a', Dwarf: '#c0623d', Halfling: '#8fb04a', Gnome: '#6f9fd8',
  'Half-Elf': '#7bc4b0', 'Half-Orc': '#7d8b5a', Dragonborn: '#d9534f', Tiefling: '#b05fb0', Orc: '#6e7f4c', Goblin: '#a3a33b',
};
const FALLBACK = ['#9f82db', '#e0956b', '#5aa7c9', '#c9b45a', '#b57a9a', '#7f9f7f'];
const raceColor = (race: string, i: number) => RACE_COLORS[race] ?? FALLBACK[i % FALLBACK.length];

const muted = { color: 'var(--text-muted)' } as const;
const secondary = { color: 'var(--text-secondary)' } as const;
const card = { backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border-subtle)' } as const;
const fmt = (n: number) => Math.round(n).toLocaleString();

function Empty({ children }: { children: string }) {
  return (
    <p className="p-4 text-center text-xs" style={muted}>
      {children}
    </p>
  );
}

function Stat({ k, v }: { k: string; v: string | number }) {
  return (
    <div className="flex justify-between gap-3 text-[11px]">
      <span style={muted}>{k}</span>
      <span className="truncate text-right" style={secondary}>{v}</span>
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-1.5">
      <h3 className="font-atlas text-[11px] font-bold tracking-wider" style={{ color: 'var(--accent-gold)' }}>
        {title.toUpperCase()}
      </h3>
      {children}
    </section>
  );
}

function RaceChart({ dataset, currentYear, maxYear, onSeekYear, theme }: Pick<OverviewDrawerProps, 'dataset' | 'currentYear' | 'maxYear' | 'onSeekYear' | 'theme'>) {
  const wrap = useRef<HTMLDivElement | null>(null);
  const cv = useRef<HTMLCanvasElement | null>(null);
  const series = useMemo(() => racePopulationSeries(dataset.snapshots), [dataset.snapshots]);

  useEffect(() => {
    const c = cv.current;
    const w = wrap.current;
    if (!c || !w || series.years.length < 2) return;
    const W = Math.max(220, w.clientWidth);
    const H = 150;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    c.width = W * dpr;
    c.height = H * dpr;
    c.style.width = `${W}px`;
    c.style.height = `${H}px`;
    const ctx = c.getContext('2d');
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    const pad = 6;
    const span = Math.max(1, maxYear);
    const sx = (y: number) => pad + (y / span) * (W - pad * 2);
    const n = series.years.length;
    const totals = series.years.map((_, j) => series.values.reduce((t, row) => t + row[j], 0));
    const peak = Math.max(1, ...totals);
    const sy = (v: number) => H - pad - (v / peak) * (H - pad * 2);
    const base = new Array<number>(n).fill(0);
    series.races.forEach((race, i) => {
      const top = series.values[i].map((v, j) => base[j] + v);
      ctx.beginPath();
      series.years.forEach((y, j) => (j ? ctx.lineTo(sx(y), sy(top[j])) : ctx.moveTo(sx(y), sy(top[j]))));
      for (let j = n - 1; j >= 0; j--) ctx.lineTo(sx(series.years[j]), sy(base[j]));
      ctx.closePath();
      ctx.fillStyle = raceColor(race, i);
      ctx.globalAlpha = 0.85;
      ctx.fill();
      ctx.globalAlpha = 1;
      top.forEach((v, j) => (base[j] = v));
    });
    ctx.strokeStyle = theme === 'dark' ? '#edf2f7' : '#211c14';
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(sx(currentYear), 2);
    ctx.lineTo(sx(currentYear), H - 2);
    ctx.stroke();
  }, [series, currentYear, maxYear, theme]);

  const seek = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    onSeekYear(Math.round(Math.min(1, Math.max(0, (e.clientX - r.left - 6) / (r.width - 12))) * Math.max(1, maxYear)));
  };

  if (series.years.length < 2) return <Empty>Not enough history yet for a chart.</Empty>;
  return (
    <div ref={wrap} className="w-full">
      <canvas ref={cv} onClick={seek} role="img" aria-label="Population by race over time. Click to seek." className="cursor-pointer rounded border" style={card} />
    </div>
  );
}

function Peoples(p: OverviewDrawerProps) {
  const frame = frameAt(p.dataset, p.currentYear);
  const rows = useMemo(() => {
    const m = racePopulationAt(frame?.settlements ?? []);
    const total = [...m.values()].reduce((t, v) => t + v.population, 0) || 1;
    return [...m.entries()].map(([race, v]) => ({ race, ...v, share: v.population / total })).sort((a, b) => b.population - a.population);
  }, [frame]);
  const order = useMemo(() => racePopulationSeries(p.dataset.snapshots).races, [p.dataset.snapshots]);
  return (
    <div className="space-y-4">
      <Section title="Population by race">
        <RaceChart {...p} />
      </Section>
      <Section title={`Year ${p.currentYear}`}>
        {rows.length === 0 && <Empty>No living settlements at this year.</Empty>}
        <table className="w-full text-[11px]">
          <tbody>
            {rows.map((r) => (
              <tr key={r.race} className="border-b" style={{ borderColor: 'var(--border-subtle)' }}>
                <td className="py-1.5 pr-2">
                  <span className="mr-1.5 inline-block h-2.5 w-2.5 rounded-sm align-middle" style={{ backgroundColor: raceColor(r.race, Math.max(0, order.indexOf(r.race))) }} />
                  {r.race}
                </td>
                <td className="py-1.5 text-right tabular-nums">{fmt(r.population)}</td>
                <td className="py-1.5 text-right tabular-nums" style={muted}>{(r.share * 100).toFixed(1)}%</td>
                <td className="py-1.5 pl-2 text-right tabular-nums" style={muted}>{r.settlements} towns</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>
    </div>
  );
}

type RealmSort = 'population' | 'towns' | 'name';

function Realms(p: OverviewDrawerProps) {
  const frame = frameAt(p.dataset, p.currentYear);
  const meta = p.dataset.metadata;
  const rows = useMemo(() => realmRows(frame?.settlements ?? [], meta, p.currentYear), [frame, meta, p.currentYear]);
  const [sort, setSort] = useState<RealmSort>('population');
  const [open, setOpen] = useState<string | null>(null);
  const alive = rows.filter((r) => r.alive).sort((a, b) => (sort === 'name' ? a.name.localeCompare(b.name) : sort === 'towns' ? b.towns.length - a.towns.length : b.population - a.population));
  const fallen = rows.filter((r) => !r.alive);
  const rulerName = (r: RealmRow) => r.capital?.ruler;

  const detail = (r: RealmRow) => {
    const f = r.faction;
    const rels = relationsFor(f, frame, meta, p.currentYear);
    const rid = f?.rulerId ?? r.capital?.rulerId ?? null;
    return (
      <div className="space-y-1.5 border-t px-2.5 py-2" style={{ borderColor: 'var(--border-subtle)' }}>
        {r.capital && (
          <Stat k="Capital" v={r.capital.name} />
        )}
        <div className="flex justify-between gap-3 text-[11px]">
          <span style={muted}>Ruler</span>
          {rid !== null && p.notableIds.has(rid) ? (
            <button type="button" className="underline" style={{ color: 'var(--accent-gold)' }} onClick={() => p.onOpenPerson(rid)}>
              {rulerName(r) ?? 'Open sheet'}
            </button>
          ) : (
            <span style={secondary}>{rulerName(r) ?? '—'}</span>
          )}
        </div>
        <Stat k="Ruling house" v={f?.rulingHouse ?? r.capital?.house ?? '—'} />
        {f && <Stat k="Government" v={f.governmentType} />}
        {f && <Stat k="Ideology" v={f.ideology} />}
        {f && <Stat k="Founded" v={`Yr ${f.foundedYear}${f.collapsedYear !== null ? ` · fell Yr ${f.collapsedYear}` : ''}`} />}
        <Stat k="Dominant race" v={r.dominantRace} />
        <Stat k="Dominant culture" v={r.dominantCulture} />
        {r.towns.length > 0 && (
          <div className="flex flex-wrap gap-1 pt-1">
            {r.towns.slice(0, 14).map((t) => (
              <button key={t.id} type="button" onClick={() => p.onSelectSettlement(t.id)} className="rounded border px-1.5 py-px text-[10px]" style={card}>
                {t.name} · {fmt(t.population)}
              </button>
            ))}
            {r.towns.length > 14 && <span className="text-[10px]" style={muted}>+{r.towns.length - 14} more</span>}
          </div>
        )}
        {rels.length > 0 && (
          <ul className="space-y-0.5 pt-1 text-[11px]">
            {rels.map((x, i) => (
              <li key={i} style={secondary}>
                <span style={{ color: x.kind === 'war' ? 'var(--accent-crimson)' : 'var(--accent-teal)' }}>{x.kind}</span> · {x.other}
                <span style={muted}> — {x.detail}</span>
              </li>
            ))}
          </ul>
        )}
        {f && (p.dataset.metadata.institutions ?? []).filter((i) => i.kind === 'political' && i.factionId === f.id).length > 0 && (
          <div className="pt-1">
            <div className="text-[10px] uppercase" style={muted}>Political Institutions</div>
            <div className="mt-1 flex flex-wrap gap-1">
              {(p.dataset.metadata.institutions ?? [])
                .filter((i) => i.kind === 'political' && i.factionId === f.id)
                .slice(0, 8)
                .map((inst) => (
                  <span key={inst.id} className="rounded border px-1.5 py-0.5 text-[10px]" style={card} title={inst.summary}>
                    {inst.name} <span style={muted}>({inst.influence ?? 0}%)</span>
                  </span>
                ))}
            </div>
          </div>
        )}
        {!f && <p className="text-[10px]" style={muted}>This export has no realm records; showing settlement-derived data only.</p>}
      </div>
    );
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between text-[11px]" style={muted}>
        <span>{alive.length} realms in Yr {p.currentYear}{fallen.length ? ` · ${fallen.length} fallen` : ''}</span>
        <select aria-label="Sort realms" value={sort} onChange={(e) => setSort(e.target.value as RealmSort)} className="h-7 rounded border px-1.5 text-xs" style={{ ...card, color: 'var(--text-primary)' }}>
          <option value="population">Sort: population</option>
          <option value="towns">Sort: towns</option>
          <option value="name">Sort: name</option>
        </select>
      </div>
      {alive.length === 0 && <Empty>No realms at this year.</Empty>}
      <ul className="space-y-1.5">
        {alive.map((r) => (
          <li key={r.key} className="rounded border" style={card}>
            <button type="button" aria-expanded={open === r.key} onClick={() => setOpen(open === r.key ? null : r.key)} className="w-full p-2.5 text-left">
              <div className="flex items-baseline justify-between gap-2">
                <span className="truncate text-[13px] font-semibold">{r.name}</span>
                <span className="shrink-0 text-[11px] tabular-nums" style={{ color: 'var(--accent-gold)' }}>{fmt(r.population)}</span>
              </div>
              <div className="text-[11px]" style={muted}>
                {r.faction ? `${r.faction.tier} · ` : ''}{r.towns.length} towns · {r.dominantRace}
              </div>
            </button>
            {open === r.key && detail(r)}
          </li>
        ))}
      </ul>
      {fallen.length > 0 && (
        <Section title="Fallen realms">
          <ul className="space-y-1">
            {fallen.map((r) => (
              <li key={r.key} className="flex justify-between gap-2 text-[11px]" style={secondary}>
                <span className="truncate">{r.name}</span>
                <span className="shrink-0" style={muted}>{r.faction?.foundedYear}–{r.faction?.collapsedYear}</span>
              </li>
            ))}
          </ul>
        </Section>
      )}
    </div>
  );
}

function Houses(p: OverviewDrawerProps) {
  const houses = p.dataset.metadata.nobleHouses ?? [];
  if (!houses.length) return <Empty>No noble house records in this export.</Empty>;
  return (
    <ul className="space-y-1.5">
      {houses.map((h) => {
        const on = p.selectedHouse === h.name;
        return (
          <li key={h.name}>
            <button type="button" aria-pressed={on} onClick={() => p.onSelectHouse(on ? null : h.name)} className="w-full rounded border p-2.5 text-left" style={{ ...card, borderColor: on ? 'var(--accent-gold)' : 'var(--border-subtle)', backgroundColor: on ? 'var(--accent-gold-bg)' : 'var(--bg-elevated)' }}>
              <div className="flex items-baseline justify-between gap-2">
                <span className="truncate text-[13px] font-semibold">House {h.name}</span>
                <span className="shrink-0 text-[11px] tabular-nums" style={{ color: 'var(--accent-gold)' }}>{Math.round(h.prestige)}</span>
              </div>
              <div className="text-[11px]" style={muted}>
                {h.race} · Yr {h.foundedYear}{h.extinctYear !== null ? `–${h.extinctYear} (extinct)` : '–'} · {h.marriagesCount} marriages
              </div>
              {h.rivalHouses.length > 0 && <div className="truncate text-[10px]" style={muted}>Rivals: {h.rivalHouses.slice(0, 4).join(', ')}</div>}
            </button>
          </li>
        );
      })}
    </ul>
  );
}

function Culture(p: OverviewDrawerProps) {
  const { cultures = [], languages = [], pantheon = [], institutions = [] } = p.dataset.metadata;
  const relInstitutions = institutions.filter((i) => i.kind === 'religious');
  const sortedCultures = [...cultures].sort((a, b) => Number(a.extinctYear !== null) - Number(b.extinctYear !== null) || a.foundedYear - b.foundedYear);
  return (
    <div className="space-y-4">
      <Section title={`Cultures (${cultures.length})`}>
        {cultures.length === 0 && <Empty>No culture records in this export.</Empty>}
        {sortedCultures.map((c) => (
          <div key={c.id} className="rounded border p-2" style={card}>
            <div className="flex justify-between text-[12px] font-semibold"><span>{c.name}</span><span style={muted}>{c.originRace}</span></div>
            <div className="text-[11px]" style={muted}>{c.ethos} · {c.nativeLanguage} · Yr {c.foundedYear}{c.extinctYear !== null ? `–${c.extinctYear}` : ''}{c.isHybrid ? ' · hybrid' : ''}</div>
          </div>
        ))}
      </Section>
      <Section title={`Languages (${languages.length})`}>
        {languages.length === 0 && <Empty>No language records in this export.</Empty>}
        {languages.map((l) => (
          <div key={l.id} className="flex justify-between gap-2 text-[11px]" style={secondary}>
            <span className="truncate">{l.name} <span style={muted}>({l.familyName}{l.isCreole ? ', creole' : ''})</span></span>
            <span className="shrink-0" style={muted}>{l.evolutionStage}{l.extinctYear !== null ? ` · † ${l.extinctYear}` : ''}</span>
          </div>
        ))}
      </Section>
      <Section title={`Pantheon (${pantheon.length})`}>
        {pantheon.length === 0 && <Empty>No pantheon records in this export.</Empty>}
        {[...pantheon].sort((a, b) => b.worshiperCount - a.worshiperCount).map((d) => (
          <div key={d.id} className="rounded border p-2" style={card}>
            <div className="flex justify-between gap-2 text-[12px] font-semibold"><span className="truncate">{d.name}</span><span className="shrink-0 tabular-nums" style={muted}>{(d.worshiperShare * 100).toFixed(0)}%</span></div>
            <div className="text-[11px]" style={muted}>{d.epithet} · {d.domain} · {d.alignment}{d.fallenYear !== null ? ` · fell Yr ${d.fallenYear}` : ''}</div>
          </div>
        ))}
      </Section>
      {relInstitutions.length > 0 && (
        <Section title={`Religious Institutions (${relInstitutions.length})`}>
          {relInstitutions.slice(0, 24).map((inst) => (
            <div key={inst.id} className="rounded border p-2" style={{ ...card, opacity: inst.active ? 1 : 0.6 }}>
              <div className="flex justify-between gap-2 text-[12px] font-semibold">
                <span className="truncate">{inst.name}</span>
                <span className="shrink-0 text-[10px]" style={muted}>{inst.institutionType.replace(/_/g, ' ')}</span>
              </div>
              <div className="text-[11px]" style={muted}>
                {inst.deityName ? `${inst.deityName} · ` : ''}
                {inst.settlementName ?? 'Unknown seat'} · Yr {inst.foundedYear} · prestige {inst.prestige ?? 0}
              </div>
            </div>
          ))}
        </Section>
      )}
    </div>
  );
}

function ArcaneLore(p: OverviewDrawerProps) {
  const {
    institutions = [],
    discoveries = [],
    artifacts = [],
    ancientCivilizations = [],
  } = p.dataset.metadata;
  const arcaneInsts = institutions.filter((i) => i.kind === 'arcane');
  return (
    <div className="space-y-4">
      <Section title={`Arcane Institutions (${arcaneInsts.length})`}>
        {arcaneInsts.length === 0 && <Empty>No arcane institutions recorded yet.</Empty>}
        {arcaneInsts.slice(0, 20).map((inst) => (
          <div key={inst.id} className="rounded border p-2" style={{ ...card, opacity: inst.active ? 1 : 0.6 }}>
            <div className="flex justify-between gap-2 text-[12px] font-semibold">
              <span className="truncate">{inst.name}</span>
              <span className="shrink-0 text-[10px]" style={{ color: '#a78bfa' }}>{inst.school ?? inst.institutionType}</span>
            </div>
            <div className="flex items-center justify-between gap-2 text-[11px]" style={muted}>
              <span>
                {inst.settlementId ? (
                  <button type="button" className="underline" style={secondary} onClick={() => p.onSelectSettlement(inst.settlementId!)}>
                    {inst.settlementName ?? `City #${inst.settlementId}`}
                  </button>
                ) : (
                  inst.settlementName ?? 'Independent'
                )}{' '}
                · Yr {inst.foundedYear}
              </span>
              <span className="tabular-nums">{inst.discoveriesCount ?? 0} discoveries</span>
            </div>
          </div>
        ))}
      </Section>

      <Section title={`Magical Discoveries (${discoveries.length})`}>
        {discoveries.length === 0 && <Empty>No magical discoveries recorded yet.</Empty>}
        {discoveries.slice(0, 24).map((d) => (
          <div key={d.id} className="rounded border p-2" style={card}>
            <div className="flex items-center justify-between gap-2 text-[12px] font-semibold">
              <span className="truncate">{d.name}</span>
              <span
                className="shrink-0 rounded border px-1.5 py-0.5 text-[10px]"
                style={{
                  borderColor: d.isForbidden ? 'var(--accent-crimson)' : 'var(--border-subtle)',
                  color: d.isForbidden ? 'var(--accent-crimson)' : 'var(--accent-gold)',
                }}
              >
                Tier {d.tier}{d.isForbidden ? ' · FORBIDDEN' : ''}
              </span>
            </div>
            <div className="text-[11px]" style={muted}>
              Yr {d.discoveredYear} · {d.school} · {d.settlementName ?? 'Unknown'}{d.researcherName ? ` · by ${d.researcherName}` : ''}
            </div>
            {d.effectSummary && <p className="mt-1 text-[11px]" style={secondary}>{d.effectSummary}</p>}
          </div>
        ))}
      </Section>

      <Section title={`Legendary Artifacts (${artifacts.length})`}>
        {artifacts.length === 0 && <Empty>No legendary artifacts forged yet.</Empty>}
        {artifacts.map((a) => (
          <div key={a.id} className="rounded border p-2" style={card}>
            <div className="flex justify-between gap-2 text-[12px] font-semibold">
              <span className="truncate">{a.name}</span>
              <span className="shrink-0 text-[10px] uppercase" style={{ color: a.isCursed ? 'var(--accent-crimson)' : 'var(--accent-gold)' }}>
                {a.status}{a.isCursed ? ' · CURSED' : ''}
              </span>
            </div>
            <div className="text-[11px]" style={muted}>
              Yr {a.originYear} · {a.creatorName} ({a.creatorRace}) · {a.archetype}
            </div>
            {a.bonusSummary && <div className="mt-0.5 text-[10px]" style={secondary}>{a.bonusSummary}</div>}
          </div>
        ))}
      </Section>

      <Section title={`Ancient Civilizations (${ancientCivilizations.length})`}>
        {ancientCivilizations.length === 0 && <Empty>No ancient civilizations cataloged.</Empty>}
        {ancientCivilizations.map((c) => (
          <div key={c.id} className="rounded border p-2" style={card}>
            <div className="flex justify-between gap-2 text-[12px] font-semibold">
              <span className="truncate">{c.name}</span>
              <span className="shrink-0 text-[10px] tabular-nums" style={{ color: c.secretUnlocked ? '#22c55e' : 'var(--accent-gold)' }}>
                {c.secretUnlocked ? 'Secret Unlocked' : `${Math.round(c.decipherProgress)}% deciphered`}
              </span>
            </div>
            <div className="text-[11px]" style={muted}>
              {c.raceLabel} · {c.riseYear} to {c.fallYear} · Ruin: {c.ruinName} · Lang: {c.languageName}
            </div>
            <div className="mt-0.5 text-[10px]" style={secondary}>
              Secret: {c.secretName} — {c.secretEffect}
            </div>
          </div>
        ))}
      </Section>
    </div>
  );
}

function HistoryMemory(p: OverviewDrawerProps) {
  const ages = p.dataset.ages.length > 0 ? p.dataset.ages : (p.dataset.metadata.ages ?? []);
  const memories = p.dataset.metadata.memories ?? [];
  const consequences = p.dataset.metadata.consequences ?? [];
  return (
    <div className="space-y-4">
      <Section title={`Dynamic Ages & Epochs (${ages.length})`}>
        {ages.length === 0 && <Empty>Run the simulation longer to segment historical ages.</Empty>}
        {ages.map((a) => (
          <div key={a.index} className="rounded border p-2.5" style={{ ...card, borderLeftWidth: '3px', borderLeftColor: a.color }}>
            <div className="flex items-baseline justify-between gap-2">
              <button
                type="button"
                onClick={() => p.onSeekYear(a.startYear)}
                className="truncate text-left font-atlas text-[12px] font-bold hover:underline"
                style={{ color: 'var(--text-primary)' }}
              >
                Era {a.roman}: {a.name}
              </button>
              <span className="shrink-0 text-[10px] tabular-nums" style={muted}>
                Yr {a.startYear}–{a.endYear}
              </span>
            </div>
            <p className="mt-1 text-[11px] leading-relaxed" style={secondary}>
              {a.narrative || a.summary}
            </p>
            {a.stats && (
              <div className="mt-1.5 flex flex-wrap gap-1.5 text-[10px] tabular-nums" style={muted}>
                <span>Wars: {a.stats.wars}</span>
                <span>· Battles: {a.stats.battles}</span>
                <span>· Discoveries: {a.stats.discoveries}</span>
                <span>· Crises: {a.stats.disasters}</span>
              </div>
            )}
          </div>
        ))}
      </Section>

      <Section title={`Historical Consequences (${consequences.length})`}>
        {consequences.length === 0 && <Empty>No structural consequences recorded yet.</Empty>}
        {consequences.slice(0, 25).map((c) => (
          <div key={c.id} className="rounded border p-2" style={card}>
            <div className="flex items-center justify-between gap-2 text-[11px] font-semibold">
              <button type="button" onClick={() => p.onSeekYear(c.year)} className="hover:underline" style={{ color: 'var(--accent-gold)' }}>
                Yr {c.year} · {c.category.replace(/_/g, ' ')}
              </button>
              <span className="truncate text-[10px]" style={muted}>{c.settlementName ?? c.factionName ?? c.triggerEventType}</span>
            </div>
            <p className="mt-0.5 text-[11px]" style={secondary}>{c.summary}</p>
            {c.longTermEffect && <div className="mt-0.5 text-[10px]" style={muted}>Legacy: {c.longTermEffect}</div>}
          </div>
        ))}
      </Section>

      <Section title={`Historical Memories & Myths (${memories.length})`}>
        {memories.length === 0 && <Empty>No historical memories recorded yet.</Empty>}
        {memories.slice(0, 25).map((m) => (
          <div key={m.id} className="rounded border p-2" style={card}>
            <div className="flex items-center justify-between gap-2 text-[11px] font-semibold">
              <span className="truncate">{m.subjectName}</span>
              <span className="shrink-0 text-[10px] tabular-nums" style={{ color: m.distorted ? '#f59e0b' : 'var(--text-muted)' }}>
                Yr {m.originYear} · {Math.round(m.accuracy * 100)}%{m.distorted ? ' distorted' : ''}
              </span>
            </div>
            <p className="mt-0.5 text-[11px]" style={secondary}>
              {m.distorted && m.misinterpretedVersion ? m.misinterpretedVersion : m.narrative}
            </p>
          </div>
        ))}
      </Section>
    </div>
  );
}

function Guilds(p: OverviewDrawerProps) {
  const { guilds = [], arcaneOrders = [] } = p.dataset.metadata;
  return (
    <div className="space-y-4">
      <Section title={`Guilds (${guilds.length})`}>
        {guilds.length === 0 && <Empty>No guild records in this export.</Empty>}
        {[...guilds].sort((a, b) => b.reputation - a.reputation).map((g) => (
          <div key={g.id} className="rounded border p-2" style={{ ...card, opacity: g.active ? 1 : 0.6 }}>
            <div className="flex justify-between gap-2 text-[12px] font-semibold"><span className="truncate">{g.name}</span><span className="shrink-0" style={muted}>{g.guildType}</span></div>
            <div className="text-[11px]" style={muted}>Led by {g.leaderName} · {fmt(g.membersCount)} members · {g.territoryCount} territories · rep {Math.round(g.reputation)}{g.active ? '' : ' · disbanded'}</div>
          </div>
        ))}
      </Section>
      <Section title={`Arcane orders (${arcaneOrders.length})`}>
        {arcaneOrders.length === 0 && <Empty>No arcane orders in this export.</Empty>}
        {arcaneOrders.map((o) => (
          <div key={o.id} className="flex justify-between gap-2 text-[11px]" style={secondary}>
            <span className="truncate">{o.name} <span style={muted}>({o.school})</span></span>
            <span className="shrink-0" style={muted}>Yr {o.foundedYear}{o.active ? '' : ' · gone'}</span>
          </div>
        ))}
      </Section>
    </div>
  );
}

function CorsairsMercs(p: OverviewDrawerProps) {
  const meta = p.dataset.metadata;
  const havens = (meta.pirateHavens ?? []).filter((h) => h.foundedYear <= p.currentYear);
  const mercs = meta.mercenaryCompanies ?? [];

  return (
    <div className="space-y-4">
      <Section title={`Pirate Havens & Corsair Fleets (${havens.length})`}>
        {havens.length === 0 && <Empty>No Pirate Havens have emerged on the seas yet.</Empty>}
        {havens.map((h) => (
          <div key={h.id} className="rounded border p-2 space-y-1" style={card}>
            <div className="flex items-center justify-between gap-2 text-[12px] font-semibold">
              <span className="truncate" style={{ color: h.status === 'PRIVATEER' ? 'var(--accent-gold)' : h.status === 'PIRATE_REPUBLIC' ? 'var(--accent-teal)' : 'var(--accent-crimson)' }}>
                {h.name}
              </span>
              <span className="shrink-0 rounded border px-1 py-px text-[9px] uppercase" style={{ borderColor: 'var(--border-strong)', color: 'var(--text-secondary)' }}>
                {h.status.replace(/_/g, ' ')}
              </span>
            </div>
            <div className="text-[11px]" style={secondary}>
              Captain {h.captainName} ({h.captainRace}) · Ambition: {h.captainAmbition}
            </div>
            <div className="flex flex-wrap gap-1">
              {h.captainFlaws.map((f) => (
                <span key={f} className="rounded border px-1 py-px text-[9px] font-semibold" style={{ borderColor: 'var(--accent-violet)', color: 'var(--accent-violet)' }}>
                  {f}
                </span>
              ))}
              {h.captainTraits.map((t) => (
                <span key={t} className="rounded border px-1 py-px text-[9px]" style={{ borderColor: 'var(--border-strong)', color: 'var(--text-secondary)' }}>
                  {t}
                </span>
              ))}
            </div>
            <div className="flex flex-wrap gap-3 text-[10px]" style={muted}>
              <span>Fleet {Math.round(h.fleetStrength)}</span>
              <span>Plunder {fmt(h.plunder)}</span>
              <span>Raids {h.raidsConducted}</span>
              <span>({Math.round(h.x)}, {Math.round(h.y)})</span>
            </div>
            {h.sponsorFactionName && (
              <div className="text-[10px] font-semibold" style={{ color: 'var(--accent-gold)' }}>
                Letter of Marque: {h.sponsorFactionName} (until Yr {h.sponsorUntilYear})
              </div>
            )}
            {h.republicSettlementId && (
              <button type="button" onClick={() => p.onSelectSettlement(h.republicSettlementId as number)} className="text-[10px] underline decoration-dotted" style={{ color: 'var(--accent-teal)' }}>
                Inspect Free Republic Settlement →
              </button>
            )}
            {h.history.length > 0 && (
              <div className="truncate text-[10px]" style={muted} title={h.history[h.history.length - 1]}>
                Latest: {h.history[h.history.length - 1]}
              </div>
            )}
          </div>
        ))}
      </Section>

      <Section title={`Free Mercenary Companies (${mercs.length})`}>
        {mercs.length === 0 && <Empty>No Free Mercenary Companies recorded.</Empty>}
        {mercs.map((m) => (
          <div key={m.id} className="rounded border p-2 space-y-1" style={card}>
            <div className="flex items-center justify-between gap-2 text-[12px] font-semibold">
              <span className="truncate" style={{ color: 'var(--accent-gold)' }}>{m.name}</span>
              <span
                className="shrink-0 rounded border px-1 py-px text-[9px] uppercase"
                style={{
                  borderColor: m.status === 'HIRED' ? 'var(--accent-teal)' : m.status === 'PRINCIPALITY' ? 'var(--accent-violet)' : 'var(--border-strong)',
                  color: m.status === 'HIRED' ? 'var(--accent-teal)' : m.status === 'PRINCIPALITY' ? 'var(--accent-violet)' : 'var(--text-secondary)',
                }}
              >
                {m.status}
              </span>
            </div>
            <div className="text-[10px] italic" style={muted}>&ldquo;{m.motto}&rdquo;</div>
            <div className="text-[11px]" style={secondary}>
              Captain {m.captainName} ({m.captainRace}) · Ambition: {m.captainAmbition}
            </div>
            <div className="flex flex-wrap gap-1">
              {m.captainFlaws.map((f) => (
                <span key={f} className="rounded border px-1 py-px text-[9px] font-semibold" style={{ borderColor: 'var(--accent-crimson)', color: 'var(--accent-crimson)' }}>
                  {f}
                </span>
              ))}
              {m.captainTraits.map((t) => (
                <span key={t} className="rounded border px-1 py-px text-[9px]" style={{ borderColor: 'var(--border-strong)', color: 'var(--text-secondary)' }}>
                  {t}
                </span>
              ))}
            </div>
            <div className="flex flex-wrap gap-3 text-[10px]" style={muted}>
              <span>Strength {Math.round(m.strength)}</span>
              <span>Loyalty Rep {Math.round(m.reputation)}</span>
              <span>Wars {m.warsFought}</span>
              <span>Betrayals {m.betrayalsCount}</span>
            </div>
            {m.hiredByFactionName && (
              <div className="text-[10px] font-semibold" style={{ color: 'var(--accent-teal)' }}>
                Under Contract: {m.hiredByFactionName} (until Yr {m.contractUntilYear})
              </div>
            )}
            {m.principalityFactionName && (
              <div className="text-[10px] font-semibold" style={{ color: 'var(--accent-violet)' }}>
                Seized Realm: {m.principalityFactionName}
              </div>
            )}
            {m.history.length > 0 && (
              <div className="truncate text-[10px]" style={muted} title={m.history[m.history.length - 1]}>
                Latest: {m.history[m.history.length - 1]}
              </div>
            )}
          </div>
        ))}
      </Section>
    </div>
  );
}

function PlanarRealms(p: OverviewDrawerProps) {
  const meta = p.dataset.metadata;
  const frame = frameAt(p.dataset, p.currentYear);
  const lords = meta.planarLords ?? [];
  const contracts = (meta.soulContracts ?? []).filter((sc) => sc.signedYear <= p.currentYear);
  const pacts = (meta.infernalPacts ?? []).filter((ip) => ip.signedYear <= p.currentYear);
  const hosts = (meta.celestialHosts ?? []).filter((h) => h.descendedYear <= p.currentYear);
  const planarArts = (meta.artifacts ?? []).filter((a) => Boolean(a.planarOrigin) && a.originYear <= p.currentYear);
  const tyrannies = (frame?.settlements ?? []).filter((s) => s.status === 'active' && s.divineTyranny);
  const cults = (frame?.settlements ?? []).filter((s) => s.status === 'active' && s.isApocalypticCult);

  const planes: Array<[string, string, string]> = [
    ['NINE_HELLS', 'Nine Hells — Archdevils (Circles I–IX)', 'var(--accent-crimson)'],
    ['THE_ABYSS', 'The Abyss — Rival Demon Lords', '#d946ef'],
    ['CELESTIAL_REALMS', 'Celestial Realms — Archangels (Mercy vs Purge)', 'var(--accent-gold)'],
  ];

  return (
    <div className="space-y-4">
      {planes.map(([planeKey, title, accent]) => {
        const group = lords.filter((l) => l.plane === planeKey);
        return (
          <Section key={planeKey} title={`${title} (${group.length})`}>
            {group.length === 0 && <Empty>No planar lords recorded for this realm.</Empty>}
            {group.map((l) => (
              <div key={l.id} className="flex items-start gap-2 rounded border p-2" style={card}>
                <PixelPortrait race={null} portraitOverride={lordPortrait(l)} size={32} />
                <div className="min-w-0 flex-1 space-y-1">
                <div className="flex items-center justify-between gap-2 text-[12px] font-semibold">
                  <span className="truncate" style={{ color: accent }}>
                    {l.name} <span className="font-normal italic" style={secondary}>· {l.epithet}</span>
                  </span>
                  <span className="shrink-0 rounded border px-1 py-px text-[9px] uppercase" style={{ borderColor: l.status === 'FALLEN' ? 'var(--accent-crimson)' : 'var(--border-strong)', color: l.status === 'FALLEN' ? 'var(--accent-crimson)' : 'var(--text-secondary)' }}>
                    {l.status} · Pwr {Math.round(l.power)}
                  </span>
                </div>
                <div className="text-[10px]" style={secondary}>
                  {l.factionAspect} · Ambition: {l.ambition}
                </div>
                <div className="flex flex-wrap gap-1">
                  {l.flaws.map((f) => (
                    <span key={f} className="rounded border px-1 py-px text-[9px] font-semibold" style={{ borderColor: 'var(--accent-violet)', color: 'var(--accent-violet)' }}>
                      {f}
                    </span>
                  ))}
                  {l.personalityTraits.map((t) => (
                    <span key={t} className="rounded border px-1 py-px text-[9px]" style={{ borderColor: 'var(--border-strong)', color: 'var(--text-secondary)' }}>
                      {t}
                    </span>
                  ))}
                </div>
                <div className="flex flex-wrap gap-3 text-[10px]" style={muted}>
                  {l.contractsBrokered > 0 && <span>Contracts: {l.contractsBrokered}</span>}
                  {l.soulsClaimed > 0 && <span>Souls: {l.soulsClaimed}</span>}
                  {l.riftsOrDescentsLed > 0 && <span>Rifts/Descents: {l.riftsOrDescentsLed}</span>}
                </div>
                {l.history.length > 0 && (
                  <div className="truncate text-[10px]" style={muted} title={l.history[l.history.length - 1]}>
                    Latest: {l.history[l.history.length - 1]}
                  </div>
                )}
                </div>
              </div>
            ))}
          </Section>
        );
      })}

      <Section title={`Personal Soul Contracts (${contracts.length})`}>
        {contracts.length === 0 && <Empty>No mortal soul contracts signed yet.</Empty>}
        {contracts.slice(0, 15).map((sc) => (
          <div key={sc.id} className="rounded border p-2 text-[11px]" style={card}>
            <div className="flex items-center justify-between gap-2 font-semibold">
              <span className="truncate">
                {p.notableIds.has(sc.characterId) ? (
                  <button type="button" onClick={() => p.onOpenPerson(sc.characterId)} className="underline decoration-dotted" style={{ color: 'var(--accent-gold)' }}>
                    {sc.characterName}
                  </button>
                ) : (
                  sc.characterName
                )}{' '}
                (House {sc.house}) ↔ {sc.lordName}
              </span>
              <span
                className="shrink-0 rounded border px-1 py-px text-[9px] uppercase"
                style={{
                  borderColor: sc.status === 'ACTIVE' ? 'var(--accent-crimson)' : sc.status === 'LOOPHOLE_BROKEN' || sc.status === 'REDEEMED' ? 'var(--accent-teal)' : 'var(--border-strong)',
                  color: sc.status === 'ACTIVE' ? 'var(--accent-crimson)' : sc.status === 'LOOPHOLE_BROKEN' || sc.status === 'REDEEMED' ? 'var(--accent-teal)' : 'var(--text-muted)',
                }}
              >
                {sc.status}
              </span>
            </div>
            <div className="mt-0.5 text-[10px]" style={secondary}>
              Yr {sc.signedYear}–{sc.resolvedYear ?? sc.dueYear}{sc.settlementName ? ` · ${sc.settlementName}` : ''} · {sc.boonSummary}
            </div>
            {sc.resolutionNote && <div className="text-[10px]" style={muted}>{sc.resolutionNote}</div>}
          </div>
        ))}
      </Section>

      <Section title={`Celestial Hosts (${hosts.length}) & Active Divine Tyrannies (${tyrannies.length})`}>
        {tyrannies.map((s) => (
          <button key={`tyr-${s.id}`} type="button" onClick={() => p.onSelectSettlement(s.id)} className="w-full rounded border p-2 text-left text-[11px]" style={{ ...card, borderColor: 'var(--accent-gold)' }}>
            <div className="font-semibold" style={{ color: 'var(--accent-gold)' }}>Divine Tyranny: {s.name}</div>
            <div className="text-[10px]" style={secondary}>Enforced by {s.divineTyrannyLord ?? 'Purge Choir'}</div>
          </button>
        ))}
        {cults.map((s) => (
          <button key={`cult-${s.id}`} type="button" onClick={() => p.onSelectSettlement(s.id)} className="w-full rounded border p-2 text-left text-[11px]" style={{ ...card, borderColor: 'var(--accent-crimson)' }}>
            <div className="font-semibold" style={{ color: 'var(--accent-crimson)' }}>Abyssal Cult: {s.apocalypticCultName ?? 'Cult'} ({s.name})</div>
          </button>
        ))}
        {hosts.length === 0 && tyrannies.length === 0 && cults.length === 0 && <Empty>No celestial descents, divine tyrannies, or cults active yet.</Empty>}
        {hosts.slice(0, 10).map((h) => (
          <div key={h.id} className="rounded border p-2 text-[11px]" style={card}>
            <div className="flex justify-between gap-2 font-semibold">
              <span>{h.lordName ? `Archangel ${h.lordName}` : `Host #${h.id}`} ({h.aspect ?? 'MERCY'})</span>
              <span className="text-[10px]" style={{ color: h.active ? 'var(--accent-teal)' : 'var(--text-muted)' }}>
                {h.active ? 'DESCENDED' : `Yr ${h.descendedYear}–${h.expiresYear}`}
              </span>
            </div>
            <div className="text-[10px]" style={muted}>
              Rifts sealed: {h.riftsClosed} · Tiles purified: {h.tilesPurified} · Vassals freed: {h.vassalsLiberated}
            </div>
          </div>
        ))}
      </Section>

      <Section title={`Faction Infernal Pacts (${pacts.length}) & Planar Artifacts (${planarArts.length})`}>
        {pacts.map((ip) => (
          <div key={`fp-${ip.id}`} className="flex justify-between gap-2 rounded border px-2 py-1.5 text-[11px]" style={card}>
            <span className="truncate font-semibold">{ip.factionName}{ip.lordName ? ` · ${ip.lordName}` : ''}</span>
            <span className="shrink-0 text-[10px]" style={{ color: ip.active ? 'var(--accent-crimson)' : 'var(--text-muted)' }}>
              {ip.active ? `ACTIVE (Y${ip.signedYear})` : `Broken Y${ip.brokenYear ?? '?'}`}
            </span>
          </div>
        ))}
        {planarArts.map((a) => (
          <div key={`pa-${a.id}`} className="rounded border p-2 text-[11px]" style={card}>
            <div className="flex justify-between gap-2 font-semibold">
              <span className="truncate">{a.name} ({a.archetype})</span>
              <span className="shrink-0 text-[9px] uppercase" style={{ color: a.planarOrigin === 'CELESTIAL_REALMS' ? 'var(--accent-gold)' : 'var(--accent-crimson)' }}>
                {a.planarOrigin?.replace(/_/g, ' ')}
              </span>
            </div>
            <div className="text-[10px]" style={muted}>{a.creatorName} · {a.bonusSummary}</div>
          </div>
        ))}
        {pacts.length === 0 && planarArts.length === 0 && <Empty>No faction infernal pacts or planar artifacts manifested yet.</Empty>}
      </Section>
    </div>
  );
}

function Wars(p: OverviewDrawerProps) {
  const meta = p.dataset.metadata;
  const frame = frameAt(p.dataset, p.currentYear);
  const names = useMemo(() => new Map(((meta.factions ?? []) as FactionInfo[]).map((f) => [f.id, f.name])), [meta.factions]);
  const wars = useMemo(
    () => ((meta.wars ?? []) as WarInfo[]).filter((w) => w.startYear <= p.currentYear).sort((a, b) => Number(isActive(b, p.currentYear)) - Number(isActive(a, p.currentYear)) || b.startYear - a.startYear),
    [meta.wars, p.currentYear],
  );
  const rel = (frame?.factionRelations ?? []).filter((r) => r.embargo || r.tradePact || r.embassy || r.status !== 'NEUTRAL');
  const nm = (id: number) => names.get(id) ?? `Realm ${id}`;
  return (
    <div className="space-y-4">
      <Section title={`Wars (${wars.length})`}>
        {meta.wars === undefined && <Empty>This export has no war records.</Empty>}
        {meta.wars !== undefined && wars.length === 0 && <Empty>No wars fought yet.</Empty>}
        {wars.map((w) => {
          const act = isActive(w, p.currentYear);
          return (
            <div key={w.id} className="rounded border p-2" style={card}>
              <div className="flex justify-between gap-2 text-[12px] font-semibold">
                <span className="truncate">{nm(w.attackerFactionId)} vs {nm(w.defenderFactionId)}</span>
                <span className="shrink-0 text-[10px]" style={{ color: act ? 'var(--accent-crimson)' : 'var(--text-muted)' }}>{act ? 'ACTIVE' : w.outcome ?? 'ended'}</span>
              </div>
              <div className="text-[11px]" style={muted}>Yr {w.startYear}{w.endYear !== null ? `–${w.endYear}` : '–'} · {w.casusBelli} · {fmt(w.casualties)} dead</div>
            </div>
          );
        })}
      </Section>
      <Section title="Diplomacy now">
        {rel.length === 0 && <Empty>No notable pacts or tensions in this year.</Empty>}
        {rel.map((r, i) => (
          <Fragment key={i}>
            <div className="flex justify-between gap-2 text-[11px]" style={secondary}>
              <span className="truncate">{nm(r.a)} ↔ {nm(r.b)}</span>
              <span className="shrink-0" style={muted}>{[r.status !== 'NEUTRAL' ? r.status : '', r.tradePact ? 'trade pact' : '', r.embassy ? 'embassy' : '', r.embargo ? 'embargo' : ''].filter(Boolean).join(' · ')}</span>
            </div>
          </Fragment>
        ))}
      </Section>
    </div>
  );
}

const isActive = (w: WarInfo, year: number) => w.endYear === null || w.endYear >= year;

function GreatWondersTab(p: OverviewDrawerProps) {
  const wonders = p.dataset.metadata.greatWonders ?? [];
  const active = wonders.filter((w) => w.status === 'UNDER_CONSTRUCTION');
  const completed = wonders.filter((w) => w.status === 'COMPLETED' || w.status === 'DAMAGED');
  const ruins = wonders.filter((w) => w.status === 'RUINED' || w.status === 'ABANDONED');

  return (
    <div className="space-y-4">
      <Section title={`Active Megaprojects & Races (${active.length})`}>
        {active.length === 0 && <Empty>No Great Wonders currently under construction.</Empty>}
        {active.map((w) => (
          <div key={w.id} className="rounded border p-2 text-[11px]" style={{ ...card, borderColor: w.contestedRace ? 'var(--accent-crimson)' : 'var(--accent-gold)' }}>
            <div className="flex items-center justify-between gap-2 font-semibold">
              <button
                type="button"
                onClick={() => p.onSelectSettlement(w.settlementId)}
                className="truncate text-left underline decoration-dotted underline-offset-2"
                style={{ color: w.isForbidden ? 'var(--accent-violet)' : 'var(--accent-gold)' }}
              >
                {w.name}
              </button>
              <span className="shrink-0 text-[10px] tabular-nums" style={{ color: w.contestedRace ? 'var(--accent-crimson)' : 'var(--accent-teal)' }}>
                {w.contestedRace ? 'CONTESTED RACE · ' : ''}{w.progress.toFixed(0)}%
              </span>
            </div>
            <div className="mt-1 h-1.5 w-full overflow-hidden rounded bg-black/25">
              <div
                className="h-full rounded"
                style={{
                  width: `${Math.min(100, Math.max(2, w.progress))}%`,
                  backgroundColor: w.contestedRace ? 'var(--accent-crimson)' : (w.isForbidden ? 'var(--accent-violet)' : 'var(--accent-gold)'),
                }}
              />
            </div>
            <div className="mt-1 text-[10px]" style={secondary}>
              Stage {w.stage}/3 ({w.stageLabel}) · {w.factionName} · {w.generationsSpan} gen(s) · Started Y{w.startedYear}
              {w.timesSabotaged > 0 ? ` · Sabotaged ${w.timesSabotaged}x` : ''}
            </div>
            <div className="mt-0.5 text-[10px]" style={muted}>{w.bonusSummary}</div>
            {w.builders.length > 0 && (
              <div className="mt-0.5 text-[10px]" style={muted}>
                Builders: {w.builders.join(' → ')}
              </div>
            )}
          </div>
        ))}
      </Section>

      <Section title={`Standing Great Wonders (${completed.length})`}>
        {completed.length === 0 && <Empty>No Great Wonders have been completed yet.</Empty>}
        {completed.map((w) => (
          <div key={w.id} className="rounded border p-2 text-[11px]" style={{ ...card, borderColor: w.status === 'DAMAGED' ? 'var(--accent-crimson)' : 'var(--border-strong)' }}>
            <div className="flex items-center justify-between gap-2 font-semibold">
              <button
                type="button"
                onClick={() => p.onSelectSettlement(w.settlementId)}
                className="truncate text-left underline decoration-dotted underline-offset-2"
                style={{ color: w.isForbidden ? 'var(--accent-violet)' : 'var(--accent-gold)' }}
              >
                ★ {w.name}
              </button>
              <span className="shrink-0 text-[10px]" style={{ color: w.status === 'DAMAGED' ? 'var(--accent-crimson)' : 'var(--accent-teal)' }}>
                {w.status === 'DAMAGED' ? `DAMAGED (Repair ${w.repairProgress.toFixed(0)}%)` : `Y${w.completedYear ?? w.startedYear}`}
              </span>
            </div>
            <div className="text-[10px]" style={secondary}>
              {w.factionName} @ {w.settlementName} · Founder: House {w.founderHouse} · {w.generationsSpan} gen(s)
              {w.timesCaptured > 0 ? ` · Captured ${w.timesCaptured}x` : ''}
              {w.timesRestored > 0 ? ` · Restored ${w.timesRestored}x` : ''}
            </div>
            <div className="mt-0.5 text-[10px]" style={muted}>{w.bonusSummary}</div>
            {w.builders.length > 0 && (
              <div className="mt-0.5 text-[10px]" style={muted}>
                Lineage: {w.builders.join(' → ')}
              </div>
            )}
          </div>
        ))}
      </Section>

      <Section title={`Wonder Ruins & Unfinished Monuments (${ruins.length})`}>
        {ruins.length === 0 && <Empty>No Wonder Ruins or lost Wonder Races recorded.</Empty>}
        {ruins.map((w) => (
          <div key={w.id} className="rounded border p-2 text-[11px]" style={card}>
            <div className="flex justify-between gap-2 font-semibold">
              <span className="truncate">{w.name}</span>
              <span className="shrink-0 text-[10px]" style={{ color: w.status === 'RUINED' ? 'var(--accent-crimson)' : 'var(--text-muted)' }}>
                {w.status === 'RUINED' ? `RUINED Y${w.ruinedYear ?? '?'}` : `ABANDONED (${w.progress.toFixed(0)}%)`}
              </span>
            </div>
            <div className="text-[10px]" style={muted}>
              {w.settlementName} ({w.factionName})
              {w.ruinedBy ? ` · Razed by ${w.ruinedBy} (Restorable)` : ''}
            </div>
            {w.history.length > 0 && (
              <div className="mt-0.5 text-[10px]" style={muted}>{w.history[w.history.length - 1]}</div>
            )}
          </div>
        ))}
      </Section>
    </div>
  );
}

function NightWildsTab(p: OverviewDrawerProps) {
  const covens = (p.dataset.metadata.vampireCovens ?? []).filter((c) => c.foundedYear <= p.currentYear);
  const packs = (p.dataset.metadata.lycanPacks ?? []).filter((pk) => pk.foundedYear <= p.currentYear);
  const hunters = (p.dataset.metadata.hunterOrders ?? []).filter((h) => h.foundedYear <= p.currentYear);

  return (
    <div className="space-y-4">
      <Section title={`Vampire Covens & Night Courts (${covens.length})`}>
        {covens.length === 0 && <Empty>No Vampire Covens or Night Courts recorded yet.</Empty>}
        {covens.map((cv) => (
          <div
            key={cv.id}
            className="rounded border p-2 text-[11px]"
            style={{
              ...card,
              borderColor: cv.status === 'NIGHT_COURT' ? 'var(--accent-crimson)' : 'var(--border-subtle)',
            }}
          >
            <div className="flex items-center justify-between gap-2 font-semibold">
              <button
                type="button"
                onClick={() => p.onSelectSettlement(cv.settlementId)}
                className="truncate text-left underline decoration-dotted underline-offset-2"
                style={{ color: cv.status === 'NIGHT_COURT' ? 'var(--accent-crimson)' : 'var(--accent-violet)' }}
              >
                ☽ {cv.name}
              </button>
              <span
                className="shrink-0 text-[10px] font-semibold"
                style={{
                  color:
                    cv.status === 'NIGHT_COURT'
                      ? 'var(--accent-crimson)'
                      : cv.status === 'HIDDEN'
                        ? 'var(--accent-violet)'
                        : 'var(--text-muted)',
                }}
              >
                {cv.status === 'HIDDEN' ? `MASQUERADE (${Math.round(cv.masqueradeSuspicion)}%)` : cv.status.replace('_', ' ')}
              </span>
            </div>
            <div className="text-[10px]" style={secondary}>
              Lord: {cv.lordName} · House {cv.bloodlineHouse} @ {cv.settlementName} · Power {cv.power} · Feedings {cv.feedingsCount}
            </div>
            {cv.memberNames.length > 1 && (
              <div className="mt-0.5 text-[10px]" style={muted}>
                Bloodline ({cv.memberNames.length}): {cv.memberNames.join(', ')}
              </div>
            )}
          </div>
        ))}
      </Section>

      <Section title={`Lycanthrope Packs (${packs.length})`}>
        {packs.length === 0 && <Empty>No Lycanthrope Packs prowling the wilds yet.</Empty>}
        {packs.map((pk) => (
          <div key={pk.id} className="rounded border p-2 text-[11px]" style={card}>
            <div className="flex items-center justify-between gap-2 font-semibold">
              <span className="truncate">
                {pk.name} ({pk.variant})
              </span>
              <span
                className="shrink-0 text-[10px]"
                style={{
                  color:
                    pk.status === 'HOLD_RULED'
                      ? 'var(--accent-gold)'
                      : pk.status === 'ROAMING'
                        ? 'var(--accent-crimson)'
                        : 'var(--text-muted)',
                }}
              >
                {pk.status.replace('_', ' ')}
              </span>
            </div>
            <div className="text-[10px]" style={secondary}>
              {pk.alphaName} · {pk.biome} · Str {pk.strength} · Rampages {pk.rampagesCount} · Infected {pk.infectedCount}
            </div>
            {pk.holdSettlementName && pk.holdSettlementId && (
              <button
                type="button"
                onClick={() => p.onSelectSettlement(pk.holdSettlementId as number)}
                className="mt-0.5 text-[10px] underline decoration-dotted"
                style={{ color: 'var(--accent-gold)' }}
              >
                Lycan Hold: {pk.holdSettlementName}
              </button>
            )}
          </div>
        ))}
      </Section>

      <Section title={`Witch & Vampire Hunter Orders (${hunters.length})`}>
        {hunters.length === 0 && <Empty>No Witch Hunter Orders mobilized yet.</Empty>}
        {hunters.map((ho) => (
          <div key={ho.id} className="rounded border p-2 text-[11px]" style={{ ...card, borderColor: ho.active ? 'var(--accent-gold)' : 'var(--border-subtle)' }}>
            <div className="flex items-center justify-between gap-2 font-semibold">
              <button
                type="button"
                onClick={() => p.onSelectSettlement(ho.headquartersSettlementId)}
                className="truncate text-left underline decoration-dotted underline-offset-2"
                style={{ color: 'var(--accent-gold)' }}
              >
                {ho.name}
              </button>
              <span className="shrink-0 text-[10px]" style={{ color: ho.active ? 'var(--accent-teal)' : 'var(--text-muted)' }}>
                {ho.active ? `Zeal ${ho.zeal}` : 'FALLEN'}
              </span>
            </div>
            <div className="text-[10px]" style={secondary}>
              {ho.grandmasterName} @ {ho.headquartersName} · Founded Y{ho.foundedYear}
            </div>
            <div className="mt-0.5 text-[10px]" style={muted}>
              Vampires Slain: {ho.vampiresSlain} (Covens: {ho.covensPurged}) · Lycans Slain: {ho.lycansSlain} (Packs: {ho.packsPurged}) · Cures: {ho.curesPerformed}
            </div>
          </div>
        ))}
      </Section>
    </div>
  );
}

function CouncilsTreatiesTab(p: OverviewDrawerProps) {
  const councils = (p.dataset.metadata.worldCouncils ?? []).filter((c) => c.year <= p.currentYear);
  const treaties = (p.dataset.metadata.multilateralTreaties ?? []).filter((t) => t.signedYear <= p.currentYear);
  const activeTreaties = treaties.filter((t) => t.active && t.expiresYear >= p.currentYear);
  const pastTreaties = treaties.filter((t) => !t.active || t.expiresYear < p.currentYear);

  return (
    <div className="space-y-4">
      <Section title={`Active Multilateral Treaties (${activeTreaties.length})`}>
        {activeTreaties.length === 0 && <Empty>No multilateral treaties currently in force.</Empty>}
        {activeTreaties.map((tr) => (
          <div
            key={tr.id}
            className="rounded border p-2 text-[11px]"
            style={{
              ...card,
              borderColor: tr.violatorNames.length > 0 ? 'var(--accent-crimson)' : 'var(--accent-teal)',
            }}
          >
            <div className="flex items-center justify-between gap-2 font-semibold">
              <button
                type="button"
                onClick={() => p.onSelectSettlement(tr.hostSettlementId)}
                className="truncate text-left underline decoration-dotted underline-offset-2"
                style={{ color: 'var(--accent-teal)' }}
              >
                ⚖ {tr.name}
              </button>
              <span className="shrink-0 text-[10px] tabular-nums" style={muted}>
                Y{tr.signedYear}–Y{tr.expiresYear}
              </span>
            </div>
            <div className="mt-0.5 text-[10px]" style={secondary}>
              {tr.effectSummary}
            </div>
            <div className="mt-1 text-[10px]" style={muted}>
              Signatories ({tr.signatoryNames.length}): {tr.signatoryNames.join(', ')}
            </div>
            {tr.violatorNames.length > 0 && (
              <div className="mt-1 rounded border px-1.5 py-0.5 text-[10px] font-semibold" style={{ borderColor: 'var(--accent-crimson)', color: 'var(--accent-crimson)' }}>
                Rogue / Pariah Violators: {tr.violatorNames.join(', ')}
                {tr.enforcementWars > 0 ? ` · Enforcement Wars: ${tr.enforcementWars}` : ''}
              </div>
            )}
          </div>
        ))}
      </Section>

      <Section title={`Historic Grand Councils (${councils.length})`}>
        {councils.length === 0 && <Empty>No World Councils or Multilateral Summits convened yet.</Empty>}
        {councils.slice(0, 25).map((c) => (
          <div key={c.id} className="rounded border p-2 text-[11px]" style={card}>
            <div className="flex items-center justify-between gap-2 font-semibold">
              <button
                type="button"
                onClick={() => p.onSelectSettlement(c.hostSettlementId)}
                className="truncate text-left underline decoration-dotted underline-offset-2"
                style={{ color: 'var(--accent-gold)' }}
              >
                {c.name}
              </button>
              <span
                className="shrink-0 text-[10px] font-semibold"
                style={{ color: c.passed ? 'var(--accent-teal)' : 'var(--accent-crimson)' }}
              >
                Y{c.year} · {c.passed ? 'RATIFIED' : 'DEADLOCKED'}
              </span>
            </div>
            <div className="text-[10px]" style={secondary}>
              Convener: {c.convenerFactionName} · Host: {c.hostSettlementName} · Trigger: {c.triggerReason}
            </div>
            <div className="mt-1 flex flex-wrap gap-2 text-[10px]">
              <span style={{ color: 'var(--accent-teal)' }}>AYE ({c.ayes.length})</span>
              <span style={{ color: 'var(--accent-crimson)' }}>NAY ({c.nays.length})</span>
              <span style={muted}>ABSTAIN ({c.abstains.length})</span>
            </div>
            <div className="mt-0.5 text-[10px]" style={muted}>{c.outcomeSummary}</div>
          </div>
        ))}
      </Section>

      {pastTreaties.length > 0 && (
        <Section title={`Expired Accords (${pastTreaties.length})`}>
          {pastTreaties.slice(0, 12).map((tr) => (
            <div key={tr.id} className="rounded border px-2 py-1.5 text-[10px]" style={card}>
              <div className="flex justify-between gap-2 font-semibold">
                <span className="truncate">{tr.name}</span>
                <span style={muted}>Y{tr.signedYear}–Y{tr.expiresYear}</span>
              </div>
              <div style={muted}>
                {tr.signatoryNames.length} signatories
                {tr.violatorNames.length > 0 ? ` · Defied by ${tr.violatorNames.join(', ')}` : ''}
              </div>
            </div>
          ))}
        </Section>
      )}
    </div>
  );
}

function LandmarksScarsTab(p: OverviewDrawerProps) {
  const [filter, setFilter] = useState<'ALL' | 'HISTORY' | 'NATURAL'>('ALL');
  const scars = (p.dataset.metadata.terrainScars ?? []).filter((sc) => sc.createdYear <= p.currentYear);
  const landmarks = (p.dataset.metadata.mapLandmarks ?? []).filter((lm) => lm.createdYear <= p.currentYear);
  const naturalLms = landmarks.filter((lm) => lm.origin === 'NATURAL');
  const historyLms = landmarks.filter((lm) => lm.origin === 'HISTORY');

  return (
    <div className="space-y-4">
      <div className="flex gap-1">
        {(['ALL', 'HISTORY', 'NATURAL'] as const).map((mode) => (
          <button
            key={mode}
            type="button"
            onClick={() => setFilter(mode)}
            className="rounded border px-2 py-0.5 text-[10px] font-semibold"
            style={{
              borderColor: filter === mode ? 'var(--accent-gold)' : 'var(--border-subtle)',
              backgroundColor: filter === mode ? 'var(--accent-gold-bg)' : 'transparent',
              color: filter === mode ? 'var(--accent-gold)' : 'var(--text-secondary)',
            }}
          >
            {mode === 'ALL'
              ? `All (${landmarks.length})`
              : mode === 'HISTORY'
                ? `Battle & Cataclysm (${historyLms.length})`
                : `Natural (${naturalLms.length})`}
          </button>
        ))}
      </div>

      {filter !== 'NATURAL' && (
        <Section title={`Terrain Mutation Scars (${scars.length})`}>
          {scars.length === 0 && (
            <Empty>No extreme battle or cataclysm terrain scars carved onto the map yet.</Empty>
          )}
          {scars.map((sc) => {
            const healPct = Math.round(sc.healedFraction * 100);
            const scarAccent =
              sc.scarType === 'ARCANE_CRATER'
                ? '#a78bfa'
                : sc.scarType === 'DRAGONSCAR'
                  ? '#f97316'
                  : sc.scarType === 'HELLFIRE_CHASM'
                    ? '#ef4444'
                    : sc.scarType === 'BLIGHTED_OSSUARY'
                      ? '#2dd4bf'
                      : sc.scarType === 'SHATTERED_MONUMENT'
                        ? '#eab308'
                        : 'var(--text-secondary)';
            return (
              <div key={sc.id} className="rounded border p-2 text-[11px]" style={{ ...card, borderColor: scarAccent }}>
                <div className="flex items-center justify-between gap-2 font-semibold">
                  <span className="truncate" style={{ color: scarAccent }}>
                    {sc.name}
                  </span>
                  <button
                    type="button"
                    onClick={() => p.onSeekYear(sc.createdYear)}
                    className="shrink-0 rounded border px-1.5 py-0.5 text-[10px] tabular-nums"
                    style={{ borderColor: 'var(--border-subtle)', color: 'var(--accent-gold)' }}
                    title="Jump timeline to when this scar formed"
                  >
                    Y{sc.createdYear}
                  </button>
                </div>
                <div className="mt-0.5 text-[10px]" style={secondary}>
                  {sc.scarType.replace(/_/g, ' ')}
                  {sc.mutatedBiome ? ` → ${sc.mutatedBiome.replace(/_/g, ' ')}` : ''} · {sc.tilesMutated} tiles
                  {sc.casualties > 0 ? ` · ${fmt(sc.casualties)} casualties` : ''}
                </div>
                <div className="mt-0.5 text-[10px]" style={muted}>
                  {sc.causeSummary}
                </div>
                <div className="mt-1 flex items-center justify-between text-[10px]" style={muted}>
                  <span>({Math.round(sc.x)}, {Math.round(sc.y)}) · r={sc.radius}</span>
                  <span>{sc.healable ? `Soil Recovery: ${healPct}%` : 'Permanent Scar'}</span>
                </div>
              </div>
            );
          })}
        </Section>
      )}

      {filter !== 'NATURAL' && historyLms.length > 0 && (
        <Section title={`Permanent History-Forged Landmarks (${historyLms.length})`}>
          {historyLms.map((lm) => (
            <div key={lm.id} className="rounded border p-2 text-[11px]" style={card}>
              <div className="flex items-center justify-between gap-2 font-semibold">
                <span className="truncate">{lm.name}</span>
                <button
                  type="button"
                  onClick={() => p.onSeekYear(lm.createdYear)}
                  className="shrink-0 text-[10px] underline decoration-dotted tabular-nums"
                  style={{ color: 'var(--accent-gold)' }}
                >
                  Y{lm.createdYear}
                </button>
              </div>
              <div className="text-[10px]" style={secondary}>
                {lm.kind.replace(/_/g, ' ')} · {lm.biome.replace(/_/g, ' ')} · ({Math.round(lm.x)}, {Math.round(lm.y)})
              </div>
              <div className="mt-0.5 text-[10px]" style={{ color: 'var(--accent-teal)' }}>
                {lm.localBonusSummary}
              </div>
            </div>
          ))}
        </Section>
      )}

      {filter !== 'HISTORY' && (
        <Section title={`Primordial Natural Landmarks (${naturalLms.length})`}>
          {naturalLms.length === 0 && <Empty>No natural landmarks recorded.</Empty>}
          {naturalLms.map((lm) => (
            <div key={lm.id} className="rounded border p-2 text-[11px]" style={{ ...card, borderColor: 'var(--accent-gold)' }}>
              <div className="flex items-center justify-between gap-2 font-semibold">
                <span className="truncate" style={{ color: 'var(--accent-gold)' }}>
                  ✦ {lm.name}
                </span>
                <span className="shrink-0 text-[10px]" style={muted}>
                  Year 0 · ({Math.round(lm.x)}, {Math.round(lm.y)})
                </span>
              </div>
              <div className="text-[10px]" style={secondary}>
                {lm.kind.replace(/_/g, ' ')} · {lm.biome.replace(/_/g, ' ')}
              </div>
              <div className="mt-0.5 text-[10px]" style={muted}>
                {lm.description}
              </div>
              <div className="mt-0.5 text-[10px]" style={{ color: 'var(--accent-teal)' }}>
                {lm.localBonusSummary}
              </div>
            </div>
          ))}
        </Section>
      )}
    </div>
  );
}

export function OverviewDrawer(props: OverviewDrawerProps) {
  const [tab, setTab] = useState<Tab>('Peoples');
  return (
    <aside className="flex h-full flex-col overflow-hidden border-l" style={{ backgroundColor: 'var(--bg-panel)', borderColor: 'var(--border-strong)' }} aria-label="World overview">
      <div className="border-b px-3 pt-3" style={{ borderColor: 'var(--border-subtle)' }}>
        <h2 className="font-atlas text-sm font-bold tracking-wider" style={{ color: 'var(--accent-gold)' }}>OVERVIEW</h2>
        <div role="tablist" aria-label="Overview sections" className="atlas-scroll -mx-1 mt-2 flex gap-1 overflow-x-auto pb-2">
          {TABS.map((t) => (
            <button key={t} role="tab" type="button" aria-selected={tab === t} onClick={() => setTab(t)} className="inline-flex shrink-0 items-center gap-1 rounded border px-2 py-1 text-[11px] font-semibold" style={{ borderColor: tab === t ? 'var(--accent-gold)' : 'var(--border-subtle)', backgroundColor: tab === t ? 'var(--accent-gold-bg)' : 'transparent', color: tab === t ? 'var(--accent-gold)' : 'var(--text-secondary)' }}>
              {TAB_BADGE[t] && <PixelIcon name={TAB_BADGE[t]} />}
              {t}
            </button>
          ))}
        </div>
      </div>
      <div role="tabpanel" className="atlas-scroll min-h-0 flex-1 overflow-y-auto p-3">
        {tab === 'Peoples' && <Peoples {...props} />}
        {tab === 'Realms' && <Realms {...props} />}
        {tab === 'Great Wonders' && <GreatWondersTab {...props} />}
        {tab === 'Landmarks & Scars' && <LandmarksScarsTab {...props} />}
        {tab === 'Houses' && <Houses {...props} />}
        {tab === 'Culture & Faith' && <Culture {...props} />}
        {tab === 'Guilds & Orders' && <Guilds {...props} />}
        {tab === 'Corsairs & Mercs' && <CorsairsMercs {...props} />}
        {tab === 'Arcane & Lore' && <ArcaneLore {...props} />}
        {tab === 'Planar Realms' && <PlanarRealms {...props} />}
        {tab === 'Night & Wilds' && <NightWildsTab {...props} />}
        {tab === 'History & Memory' && <HistoryMemory {...props} />}
        {tab === 'Councils & Treaties' && <CouncilsTreatiesTab {...props} />}
        {tab === 'Wars & Diplomacy' && <Wars {...props} />}
      </div>
    </aside>
  );
}
