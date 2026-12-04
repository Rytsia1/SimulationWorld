import type {
  HistoryEvent,
  HouseInfo,
  SettlementFrame,
  SimulationDataset,
  SnapshotFrame,
} from './types';

/**
 * Binary-search snapshot frames and linearly interpolate settlement populations & dragon counts
 * so scrubbing or playback at any speed runs smoothly at 60 FPS across 10,000 years.
 */
export function getInterpolatedSnapshot(
  snapshots: SnapshotFrame[],
  year: number,
): SnapshotFrame {
  if (snapshots.length === 0) {
    return {
      year: Math.round(year),
      totalPopulation: 0,
      activeSettlements: 0,
      avgTechLevel: 0,
      dragonbondHouses: 0,
      dragonPopulation: 0,
      migrationYear: false,
      settlements: [],
    };
  }

  if (year <= snapshots[0].year) return snapshots[0];
  const last = snapshots[snapshots.length - 1];
  if (year >= last.year) return last;

  let lo = 0;
  let hi = snapshots.length - 1;
  while (lo + 1 < hi) {
    const mid = (lo + hi) >> 1;
    if (snapshots[mid].year <= year) {
      lo = mid;
    } else {
      hi = mid;
    }
  }

  const a = snapshots[lo];
  const b = snapshots[hi];
  const span = Math.max(1, b.year - a.year);
  const t = Math.max(0, Math.min(1, (year - a.year) / span));

  if (t < 0.001) return a;
  if (t > 0.999) return b;

  const bById = new Map<number, SettlementFrame>();
  for (const s of b.settlements) {
    bById.set(s.id, s);
  }

  const merged: SettlementFrame[] = [];
  const seen = new Set<number>();

  for (const sa of a.settlements) {
    seen.add(sa.id);
    const sb = bById.get(sa.id);
    if (sb) {
      merged.push({
        ...sa,
        x: sa.x + (sb.x - sa.x) * t,
        y: sa.y + (sb.y - sa.y) * t,
        population: Math.round(sa.population + (sb.population - sa.population) * t),
        tech: Number((sa.tech + (sb.tech - sa.tech) * t).toFixed(2)),
        house: t >= 0.5 ? sb.house : sa.house,
        ruler: t >= 0.5 ? sb.ruler : sa.ruler,
        shielded: t >= 0.5 ? sb.shielded : sa.shielded,
        status: t >= 0.5 ? sb.status : sa.status,
        faction: t >= 0.5 ? sb.faction : sa.faction,
        hasArchive: t >= 0.5 ? sb.hasArchive : sa.hasArchive,
        knownTechsCount: t >= 0.5 ? sb.knownTechsCount : sa.knownTechsCount,
        race: t >= 0.5 ? sb.race : sa.race,
        subrace: t >= 0.5 ? sb.subrace : sa.subrace,
        isLichRuled: t >= 0.5 ? sb.isLichRuled : sa.isLichRuled,
        undeadRatio: Number(
          ((sa.undeadRatio ?? 0) + ((sb.undeadRatio ?? 0) - (sa.undeadRatio ?? 0)) * t).toFixed(3),
        ),
        shadowCells: t >= 0.5 ? sb.shadowCells : sa.shadowCells,
        rulerClass: t >= 0.5 ? sb.rulerClass : sa.rulerClass,
        rulerLevel: t >= 0.5 ? sb.rulerLevel : sa.rulerLevel,
        artifacts: t >= 0.5 ? sb.artifacts : sa.artifacts,
        tradeImports: t >= 0.5 ? sb.tradeImports : sa.tradeImports,
        tradeExports: t >= 0.5 ? sb.tradeExports : sa.tradeExports,
        tradeShockYears: t >= 0.5 ? sb.tradeShockYears : sa.tradeShockYears,
        tradeUnrest: Number(
          ((sa.tradeUnrest ?? 0) + ((sb.tradeUnrest ?? 0) - (sa.tradeUnrest ?? 0)) * t).toFixed(1),
        ),
        dominantFaithId: t >= 0.5 ? sb.dominantFaithId : sa.dominantFaithId,
        faithSect: t >= 0.5 ? sb.faithSect : sa.faithSect,
        faithDevotion: t >= 0.5 ? sb.faithDevotion : sa.faithDevotion,
        isApocalypticCult: t >= 0.5 ? sb.isApocalypticCult : sa.isApocalypticCult,
        apocalypticCultName: t >= 0.5 ? sb.apocalypticCultName : sa.apocalypticCultName,
      });
    } else {
      merged.push(sa);
    }
  }

  for (const sb of b.settlements) {
    if (!seen.has(sb.id) && t >= 0.5) {
      merged.push(sb);
    }
  }

  // Smoothly interpolate active Adventuring Parties moving across the 60x60 grid
  const bParties = new Map((b.activeParties ?? []).map((p) => [p.id, p]));
  const mergedParties = (a.activeParties ?? []).map((pa) => {
    const pb = bParties.get(pa.id);
    if (!pb) return pa;
    return {
      ...(t >= 0.5 ? pb : pa),
      x: Number((pa.x + (pb.x - pa.x) * t).toFixed(2)),
      y: Number((pa.y + (pb.y - pa.y) * t).toFixed(2)),
    };
  });

  return {
    year: Math.round(year),
    totalPopulation: Math.round(a.totalPopulation + (b.totalPopulation - a.totalPopulation) * t),
    activeSettlements: t >= 0.5 ? b.activeSettlements : a.activeSettlements,
    avgTechLevel: Number((a.avgTechLevel + (b.avgTechLevel - a.avgTechLevel) * t).toFixed(2)),
    dragonbondHouses: t >= 0.5 ? b.dragonbondHouses : a.dragonbondHouses,
    dragonPopulation: Math.round(a.dragonPopulation + (b.dragonPopulation - a.dragonPopulation) * t),
    weaveStability: Number(
      ((a.weaveStability ?? 100) + ((b.weaveStability ?? 100) - (a.weaveStability ?? 100)) * t).toFixed(1),
    ),
    spellplagueActive: t >= 0.5 ? Boolean(b.spellplagueActive) : Boolean(a.spellplagueActive),
    migrationYear: a.migrationYear || b.migrationYear,
    activeParties: mergedParties,
    activeQuests: t >= 0.5 ? (b.activeQuests ?? []) : (a.activeQuests ?? []),
    activeTradeRoutes: t >= 0.5 ? (b.activeTradeRoutes ?? []) : (a.activeTradeRoutes ?? []),
    livingDungeons: t >= 0.5 ? (b.livingDungeons ?? []) : (a.livingDungeons ?? []),
    settlements: merged,
  };
}

/**
 * Binary-search upper bound: index of last event with event.year <= year.
 */
export function findLastEventIndexAtYear(events: HistoryEvent[], year: number): number {
  let lo = 0;
  let hi = events.length - 1;
  let ans = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (events[mid].year <= year) {
      ans = mid;
      lo = mid + 1;
    } else {
      hi = mid - 1;
    }
  }
  return ans;
}

/**
 * Retrieve events within [year - windowYears, year] via binary search in O(log N + k).
 */
export function getRecentEventsInWindow(
  events: HistoryEvent[],
  year: number,
  windowYears: number,
  minImpact = 6,
): HistoryEvent[] {
  const endIdx = findLastEventIndexAtYear(events, year);
  if (endIdx < 0) return [];
  const startYear = year - windowYears;
  const result: HistoryEvent[] = [];
  for (let i = endIdx; i >= 0; i--) {
    const ev = events[i];
    if (ev.year < startYear) break;
    if (ev.impactScore >= minImpact) {
      result.push(ev);
    }
  }
  return result;
}

/**
 * Finalize derived indices (houses, majorEvents, settlementCoords) on any loaded dataset.
 */
export function finalizeDataset(
  partial: Omit<SimulationDataset, 'houses' | 'majorEvents' | 'settlementCoords'>,
): SimulationDataset {
  const snapshots = [...partial.snapshots].sort((a, b) => a.year - b.year);
  const events = [...partial.events].sort((a, b) => a.year - b.year || a.id - b.id);

  const settlementCoords: Record<number, { x: number; y: number; name: string }> = {};
  const houseMap = new Map<
    string,
    { firstYear: number; lastYear: number; peakSettlements: number; eventCount: number; dragonbound: boolean }
  >();
  const bondedSet = new Set(partial.metadata.everBondedHouses);

  for (const snap of snapshots) {
    const countsThisYear = new Map<string, number>();
    for (const s of snap.settlements) {
      settlementCoords[s.id] = { x: s.x, y: s.y, name: s.name };
      if (!s.house || s.house === 'Unclaimed') continue;
      if (s.status === 'active') {
        countsThisYear.set(s.house, (countsThisYear.get(s.house) ?? 0) + 1);
      }
      const existing = houseMap.get(s.house);
      if (!existing) {
        houseMap.set(s.house, {
          firstYear: snap.year,
          lastYear: snap.year,
          peakSettlements: s.status === 'active' ? 1 : 0,
          eventCount: 0,
          dragonbound: bondedSet.has(s.house) || s.shielded,
        });
      } else {
        existing.firstYear = Math.min(existing.firstYear, snap.year);
        existing.lastYear = Math.max(existing.lastYear, snap.year);
        if (s.shielded) existing.dragonbound = true;
      }
    }
    for (const [h, cnt] of countsThisYear) {
      const entry = houseMap.get(h);
      if (entry && cnt > entry.peakSettlements) {
        entry.peakSettlements = cnt;
      }
    }
  }

  for (const ev of events) {
    if (ev.settlementId !== null && settlementCoords[ev.settlementId]) {
      ev.x = settlementCoords[ev.settlementId].x;
      ev.y = settlementCoords[ev.settlementId].y;
    }
    if (ev.houseHint) {
      const entry = houseMap.get(ev.houseHint);
      if (entry) {
        entry.eventCount += 1;
        if (ev.eventType === 'DRAGONBOND_FORGED') entry.dragonbound = true;
      } else {
        houseMap.set(ev.houseHint, {
          firstYear: ev.year,
          lastYear: ev.year,
          peakSettlements: 1,
          eventCount: 1,
          dragonbound: bondedSet.has(ev.houseHint) || ev.eventType === 'DRAGONBOND_FORGED',
        });
      }
    }
  }

  const houses: HouseInfo[] = Array.from(houseMap.entries())
    .map(([name, info]) => ({ name, ...info }))
    .sort((a, b) => {
      if (a.dragonbound !== b.dragonbound) return a.dragonbound ? -1 : 1;
      const spanDiff = b.lastYear - b.firstYear - (a.lastYear - a.firstYear);
      if (spanDiff !== 0) return spanDiff;
      return b.eventCount - a.eventCount;
    });

  const majorEvents = events.filter((e) => e.impactScore >= 8);

  return {
    metadata: partial.metadata,
    regions: partial.regions,
    snapshots,
    events,
    houses,
    majorEvents,
    settlementCoords,
  };
}
