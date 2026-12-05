import type {
  HistoricalAge,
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
        rulerId: t >= 0.5 ? sb.rulerId : sa.rulerId,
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
        arcaneLevel: Number(
          ((sa.arcaneLevel ?? 0) + ((sb.arcaneLevel ?? 0) - (sa.arcaneLevel ?? 0)) * t).toFixed(2),
        ),
        leyFlux: t >= 0.5 ? sb.leyFlux : sa.leyFlux,
        academyName: t >= 0.5 ? sb.academyName : sa.academyName,
        arcaneOrderName: t >= 0.5 ? sb.arcaneOrderName : sa.arcaneOrderName,
        hasMythal: t >= 0.5 ? sb.hasMythal : sa.hasMythal,
        mythalName: t >= 0.5 ? sb.mythalName : sa.mythalName,
        guilds: t >= 0.5 ? sb.guilds : sa.guilds,
        urbanTier: t >= 0.5 ? sb.urbanTier : sa.urbanTier,
        buildings: t >= 0.5 ? sb.buildings : sa.buildings,
        regentName: t >= 0.5 ? sb.regentName : sa.regentName,
        regentHouse: t >= 0.5 ? sb.regentHouse : sa.regentHouse,
        marriedHouses: t >= 0.5 ? sb.marriedHouses : sa.marriedHouses,
        rivalHouses: t >= 0.5 ? sb.rivalHouses : sa.rivalHouses,
        claimsCount: t >= 0.5 ? sb.claimsCount : sa.claimsCount,
        diaspora: t >= 0.5 ? sb.diaspora : sa.diaspora,
        culturalDiversity: Number(
          ((sa.culturalDiversity ?? 0) + ((sb.culturalDiversity ?? 0) - (sa.culturalDiversity ?? 0)) * t).toFixed(3),
        ),
        refugeeStrainYears: t >= 0.5 ? sb.refugeeStrainYears : sa.refugeeStrainYears,
        ancientSecrets: t >= 0.5 ? sb.ancientSecrets : sa.ancientSecrets,
        decipheredLanguages: t >= 0.5 ? sb.decipheredLanguages : sa.decipheredLanguages,
        civicTraditions: t >= 0.5 ? sb.civicTraditions : sa.civicTraditions,
        lastFestival: t >= 0.5 ? sb.lastFestival : sa.lastFestival,
        cultureId: t >= 0.5 ? sb.cultureId : sa.cultureId,
        cultureName: t >= 0.5 ? sb.cultureName : sa.cultureName,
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
    activeJourneys: t >= 0.5 ? (b.activeJourneys ?? []) : (a.activeJourneys ?? []),
    factionRelations: t >= 0.5 ? (b.factionRelations ?? []) : (a.factionRelations ?? []),
    livingDungeons: t >= 0.5 ? (b.livingDungeons ?? []) : (a.livingDungeons ?? []),
    activeMigrations: t >= 0.5 ? (b.activeMigrations ?? []) : (a.activeMigrations ?? []),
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
  partial: Omit<SimulationDataset, 'houses' | 'majorEvents' | 'ages' | 'settlementCoords'>,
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
  const ages: HistoricalAge[] =
    partial.metadata.ages && partial.metadata.ages.length > 0
      ? partial.metadata.ages
      : computeDynamicAgesFallback(events, partial.metadata.years);

  return {
    metadata: {
      ...partial.metadata,
      ages,
    },
    regions: partial.regions,
    snapshots,
    events,
    houses,
    majorEvents,
    ages,
    settlementCoords,
  };
}

const ROMANS = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII'];

const THEME_COLORS: Record<string, string> = {
  EMBERS: '#e07a3f',
  BLOOD_WAR: '#c026d3',
  SPELLPLAGUE: '#0ea5e9',
  UNDEAD: '#10b981',
  SCHISM: '#f43f5e',
  TRADE: '#eab308',
  FRACTURED: '#ef4444',
  RELICS: '#8b5cf6',
};

const THEME_TITLES: Record<string, string[]> = {
  EMBERS: ['The Age of Embers', 'The Wyrmfire Reckoning', 'The Ash-Choked Centuries', 'The Second Age of Embers'],
  BLOOD_WAR: ['The First Blood War', 'The Second Blood War', 'The Abyssal Reckoning', 'The Infernal Tide'],
  SPELLPLAGUE: ['The Blue-Fire Dark Age', 'The Shattered Weave', 'The Netherese Hubris', 'The Dead-Magic Centuries'],
  UNDEAD: ['The Undying Reign', 'The Pale Dominion', 'The Phylactery Wars', 'The Ashen Necropolis'],
  SCHISM: ['The Age of Schisms', 'The Fractured Faiths', 'The Twilight of the Gods', 'The Heretic Crusades'],
  TRADE: ['The Long Trade', 'The Gilded Crossroads', 'The Merchant Centuries', 'The Caravan Era'],
  FRACTURED: ['The Fractured Millennium', 'The Age of Broken Crowns', 'The Iron Strife', 'The Sundering Wars'],
  RELICS: ['The Age of Relics', "The Delvers' Dawn", 'The Heroic Renaissance', 'The Unburied Past'],
};

function classifyEventTheme(rawType: string): string | null {
  const u = rawType.toUpperCase();
  if (u.includes('DRAGON') || u.includes('WYRM') || u === 'VOLCANIC_ERUPTION' || u === 'ASH_WINTER_BLIGHT') return 'EMBERS';
  if (u.includes('RIFT') || u.includes('BLOOD_WAR') || u.includes('PACT') || u.includes('CELESTIAL') || u.includes('CHOSEN') || u === 'CORPSE_BOMB_OUTBREAK') return 'BLOOD_WAR';
  if (u.includes('SPELLPLAGUE') || u.includes('DEAD_MAGIC') || u === 'FORBIDDEN_RITUAL_SUCCEEDED' || u === 'TECH_LOST' || u === 'ARCHIVE_BURNED') return 'SPELLPLAGUE';
  if (u.includes('LICH') || u.includes('NECROPOLIS')) return 'UNDEAD';
  if (u.includes('FAITH') || u.includes('DEITY') || u === 'MORTAL_ASCENSION' || u.includes('CULT') || u === 'HOLY_WAR_DECLARED') return 'SCHISM';
  if (u.includes('TRADE') || u === 'ZHENTARIM_SMUGGLING' || u === 'FAUNA_DOMESTICATED' || u === 'ARCHIVE_BUILT' || u === 'ALLIANCE_FORMED') return 'TRADE';
  if (u.includes('WAR') || u.includes('BATTLE') || u.includes('SACKED') || u.includes('SECESSION') || u.includes('COUP') || u === 'SETTLEMENT_RAZED') return 'FRACTURED';
  if (u.includes('ARTIFACT') || u.includes('DUNGEON') || u === 'TECH_REDISCOVERED' || u === 'HERO_RETIRED' || u === 'COLONY_FOUNDED') return 'RELICS';
  return null;
}

/**
 * Deterministic browser fallback mirroring extractor.py Dynamic Ages for .db / .jsonl files
 * that do not include precomputed metadata.ages.
 */
export function computeDynamicAgesFallback(events: HistoryEvent[], maxYear: number): HistoricalAge[] {
  const safeMax = Math.max(1, Math.round(maxYear));
  if (events.length === 0) {
    return [
      {
        index: 1,
        roman: 'I',
        name: 'The Dawn Era',
        theme: 'RELICS',
        color: THEME_COLORS.RELICS,
        startYear: 0,
        endYear: safeMax,
        eventCount: 0,
        summary: 'A quiet era of early settlement.',
      },
    ];
  }

  const targetBins = Math.max(4, Math.min(28, safeMax >= 2000 ? Math.floor(safeMax / 350) : Math.max(4, Math.floor(safeMax / 120))));
  const winSize = Math.max(50, Math.round(safeMax / targetBins));
  const numBins = Math.max(1, Math.ceil(safeMax / winSize));
  const binScores: Array<Record<string, number>> = Array.from({ length: numBins }, () => ({}));
  const binCounts = new Array<number>(numBins).fill(0);
  const binTopByTheme: Array<Record<string, HistoryEvent>> = Array.from({ length: numBins }, () => ({}));
  const globalTotals: Record<string, number> = {};

  for (const ev of events) {
    const b = Math.min(numBins - 1, Math.max(0, Math.floor(ev.year / winSize)));
    binCounts[b] += 1;
    const theme = classifyEventTheme(ev.eventType);
    if (theme) {
      const w = Math.pow(Math.max(1, ev.impactScore - 3), 1.45);
      binScores[b][theme] = (binScores[b][theme] ?? 0) + w;
      globalTotals[theme] = (globalTotals[theme] ?? 0) + w;
      const prevTop = binTopByTheme[b][theme];
      if (!prevTop || ev.impactScore > prevTop.impactScore) {
        binTopByTheme[b][theme] = ev;
      }
    }
  }

  const totalGlobal = Object.values(globalTotals).reduce((a, b) => a + b, 0) || 1;
  const segments: Array<{ theme: string; startYear: number; endYear: number; eventCount: number; top: HistoryEvent | null }> = [];

  for (let b = 0; b < numBins; b++) {
    const scores = binScores[b];
    const keys = Object.keys(scores).sort();
    let bestTheme = 'RELICS';
    if (keys.length > 0) {
      const binTotal = Object.values(scores).reduce((a, c) => a + c, 0) || 1;
      let bestLift = -1;
      for (const theme of keys) {
        const localShare = scores[theme] / binTotal;
        const globalShare = Math.max(0.015, (globalTotals[theme] ?? 1) / totalGlobal);
        const lift = localShare / Math.pow(globalShare, 0.92);
        if (lift > bestLift) {
          bestLift = lift;
          bestTheme = theme;
        }
      }
    }
    const st = b * winSize;
    const en = Math.min(safeMax, (b + 1) * winSize);
    const topEv = binTopByTheme[b][bestTheme] ?? null;
    const prev = segments[segments.length - 1];
    if (prev && prev.theme === bestTheme) {
      prev.endYear = en;
      prev.eventCount += binCounts[b];
      if (topEv && (!prev.top || topEv.impactScore > prev.top.impactScore)) {
        prev.top = topEv;
      }
    } else {
      segments.push({ theme: bestTheme, startYear: st, endYear: en, eventCount: binCounts[b], top: topEv });
    }
  }

  while (segments.length > 11) {
    let minIdx = 0;
    let minSpan = Infinity;
    for (let i = 0; i < segments.length; i++) {
      const span = segments[i].endYear - segments[i].startYear;
      if (span < minSpan) {
        minSpan = span;
        minIdx = i;
      }
    }
    const seg = segments.splice(minIdx, 1)[0];
    const targetIdx =
      minIdx === 0
        ? 0
        : minIdx >= segments.length
          ? segments.length - 1
          : segments[minIdx - 1].endYear - segments[minIdx - 1].startYear >=
              segments[minIdx].endYear - segments[minIdx].startYear
            ? minIdx - 1
            : minIdx;
    segments[targetIdx].startYear = Math.min(segments[targetIdx].startYear, seg.startYear);
    segments[targetIdx].endYear = Math.max(segments[targetIdx].endYear, seg.endYear);
    segments[targetIdx].eventCount += seg.eventCount;
  }

  const used: Record<string, number> = {};
  const ages: HistoricalAge[] = segments.map((seg, i) => {
    const occ = used[seg.theme] ?? 0;
    used[seg.theme] = occ + 1;
    const pool = THEME_TITLES[seg.theme] ?? ['The Turning Age'];
    const name = occ < pool.length ? pool[occ] : `${pool[0]} (${ROMANS[occ] ?? occ + 1})`;
    const rawSum = seg.top?.summary ?? `Dominated by ${seg.theme.toLowerCase().replace(/_/g, ' ')} events.`;
    return {
      index: i + 1,
      roman: ROMANS[i] ?? String(i + 1),
      name,
      theme: seg.theme,
      color: THEME_COLORS[seg.theme] ?? '#d4a24c',
      startYear: seg.startYear,
      endYear: seg.endYear,
      eventCount: seg.eventCount,
      summary: rawSum.length > 135 ? `${rawSum.slice(0, 132)}...` : rawSum,
    };
  });
  if (ages.length > 0) {
    ages[0].startYear = 0;
    ages[ages.length - 1].endYear = safeMax;
  }
  return ages;
}
