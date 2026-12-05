import type { FactionInfo, SettlementFrame, SimulationDataset, SnapshotFrame, WarInfo, WorldMetadata } from './types';

/** Race population per snapshot: a settlement's native share (pop - diaspora) plus each diaspora group. */
export function racePopulationAt(settlements: SettlementFrame[]): Map<string, { population: number; settlements: number }> {
  const out = new Map<string, { population: number; settlements: number }>();
  const add = (race: string, pop: number, town: boolean) => {
    if (pop <= 0) return;
    const cur = out.get(race) ?? { population: 0, settlements: 0 };
    cur.population += pop;
    if (town) cur.settlements += 1;
    out.set(race, cur);
  };
  for (const s of settlements) {
    if (s.status !== 'active') continue;
    const dia = s.diaspora ?? {};
    let foreign = 0;
    for (const [race, n] of Object.entries(dia)) {
      foreign += n;
      add(race, n, false);
    }
    add(s.race ?? 'Unknown', Math.max(0, s.population - foreign), true);
  }
  return out;
}

export interface RaceSeries {
  races: string[]; // ordered by latest population, largest first
  years: number[];
  values: number[][]; // [race index][year index]
}

const seriesCache = new WeakMap<SnapshotFrame[], RaceSeries>();

export function racePopulationSeries(snapshots: SnapshotFrame[]): RaceSeries {
  const hit = seriesCache.get(snapshots);
  if (hit) return hit;
  const per = snapshots.map((s) => racePopulationAt(s.settlements));
  const totals = new Map<string, number>();
  per.forEach((m) => m.forEach((v, r) => totals.set(r, (totals.get(r) ?? 0) + v.population)));
  const races = [...totals.keys()].sort((a, b) => (totals.get(b) ?? 0) - (totals.get(a) ?? 0));
  const res: RaceSeries = {
    races,
    years: snapshots.map((s) => s.year),
    values: races.map((r) => per.map((m) => m.get(r)?.population ?? 0)),
  };
  seriesCache.set(snapshots, res);
  return res;
}

export interface RealmRow {
  key: string;
  name: string;
  faction?: FactionInfo;
  alive: boolean;
  towns: SettlementFrame[];
  population: number;
  capital?: SettlementFrame;
  dominantRace: string;
  dominantCulture: string;
}

const top = (counts: Map<string, number>): string =>
  [...counts.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] ?? '—';

/** One row per realm at the given frame; fallen realms (known only from `metadata.factions`) come last. */
export function realmRows(settlements: SettlementFrame[], metadata: WorldMetadata, year: number): RealmRow[] {
  const byName = new Map(((metadata.factions ?? []) as FactionInfo[]).map((f) => [f.name, f]));
  const groups = new Map<string, SettlementFrame[]>();
  for (const s of settlements) {
    if (s.status !== 'active' || !s.faction) continue;
    (groups.get(s.faction) ?? groups.set(s.faction, []).get(s.faction)!).push(s);
  }
  const rows: RealmRow[] = [];
  for (const [name, towns] of groups) {
    const faction = byName.get(name);
    const race = new Map<string, number>();
    const culture = new Map<string, number>();
    for (const t of towns) {
      race.set(t.race ?? '—', (race.get(t.race ?? '—') ?? 0) + t.population);
      if (t.cultureName) culture.set(t.cultureName, (culture.get(t.cultureName) ?? 0) + t.population);
    }
    const sorted = [...towns].sort((a, b) => b.population - a.population);
    rows.push({
      key: name,
      name,
      faction,
      alive: true,
      towns: sorted,
      population: towns.reduce((n, t) => n + t.population, 0),
      capital: towns.find((t) => t.id === faction?.capitalSettlementId) ?? sorted[0],
      dominantRace: top(race),
      dominantCulture: top(culture),
    });
  }
  rows.sort((a, b) => b.population - a.population);
  const fallen = ((metadata.factions ?? []) as FactionInfo[])
    .filter((f) => !groups.has(f.name) && f.foundedYear <= year && (f.collapsedYear ?? Infinity) <= year)
    .sort((a, b) => (b.collapsedYear ?? 0) - (a.collapsedYear ?? 0));
  for (const f of fallen) {
    rows.push({ key: `f${f.id}`, name: f.name, faction: f, alive: false, towns: [], population: 0, dominantRace: f.race, dominantCulture: '—' });
  }
  return rows;
}

export interface Relation {
  other: string;
  kind: 'war' | 'ally' | 'vassal' | 'pact' | 'embargo';
  detail: string;
}

/** Wars (from metadata.wars) and current diplomacy (from snapshot factionRelations) for one realm. */
export function relationsFor(faction: FactionInfo | undefined, frame: SnapshotFrame | undefined, metadata: WorldMetadata, year: number): Relation[] {
  if (!faction) return [];
  const names = new Map(((metadata.factions ?? []) as FactionInfo[]).map((f) => [f.id, f.name]));
  const out: Relation[] = [];
  for (const w of (metadata.wars ?? []) as WarInfo[]) {
    if (w.startYear > year || (w.endYear !== null && w.endYear < year)) continue;
    const att = w.attackerFactionId === faction.id || w.attackerAllies.includes(faction.id);
    const def = w.defenderFactionId === faction.id || w.defenderAllies.includes(faction.id);
    if (!att && !def) continue;
    const foe = att ? w.defenderFactionId : w.attackerFactionId;
    out.push({ other: names.get(foe) ?? `Realm ${foe}`, kind: 'war', detail: `since Yr ${w.startYear}${w.casusBelli ? ` · ${w.casusBelli}` : ''}` });
  }
  for (const r of frame?.factionRelations ?? []) {
    if (r.a !== faction.id && r.b !== faction.id) continue;
    const other = names.get(r.a === faction.id ? r.b : r.a) ?? '—';
    const status = r.status.toLowerCase();
    if (r.embargo) out.push({ other, kind: 'embargo', detail: 'embargo' });
    else if (status.includes('alli')) out.push({ other, kind: 'ally', detail: r.status });
    else if (r.tradePact) out.push({ other, kind: 'pact', detail: 'trade pact' });
    else if (status.includes('vassal')) out.push({ other, kind: 'vassal', detail: r.status });
  }
  return out;
}

export const frameAt = (d: SimulationDataset, year: number): SnapshotFrame | undefined => {
  let best: SnapshotFrame | undefined;
  for (const s of d.snapshots) if (s.year <= year) best = s;
  return best ?? d.snapshots[0];
};
