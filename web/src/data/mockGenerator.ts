import { finalizeDataset } from './timelineIndex';
import { valueNoise } from '../map/geometry';
import {
  extractHouseHint,
  type BiomeGridData,
  mapRawEventTypeToCategory,
  type HistoryEvent,
  type NotableInfo,
  type RegionSite,
  type SettlementFrame,
  type SimulationDataset,
  type SnapshotFrame,
} from './types';

function mulberry32(seed: number): () => number {
  let t = seed >>> 0;
  return () => {
    t += 0x6d2b79f5;
    let r = Math.imul(t ^ (t >>> 15), 1 | t);
    r ^= r + Math.imul(r ^ (r >>> 7), 61 | r);
    return ((r ^ (r >>> 14)) >>> 0) / 4294967296;
  };
}

const MOCK_CLASSES: Array<[string, string[], string[], string[]]> = [
  ['Fighter', ['Champion', 'Battle Master'], ['STR', 'CON'], ['Athletics', 'Intimidation']],
  ['Wizard', ['Evocation', 'Abjuration'], ['INT', 'WIS'], ['Arcana', 'History']],
  ['Cleric', ['Life', 'Knowledge'], ['WIS', 'CHA'], ['Medicine', 'Religion']],
  ['Rogue', ['Thief', 'Assassin'], ['DEX', 'INT'], ['Stealth', 'Deception']],
  ['Paladin', ['Devotion', 'Vengeance'], ['WIS', 'CHA'], ['Persuasion', 'Religion']],
  ['Bard', ['Lore', 'Glamour'], ['DEX', 'CHA'], ['Performance', 'Persuasion']],
];

/** A dozen plausible notable people so the Notables drawer works on the built-in mock world. */
function buildMockNotables(seed: number, snapshots: SnapshotFrame[], years: number): NotableInfo[] {
  const rng = mulberry32(seed + 7919);
  const base = snapshots[Math.min(snapshots.length - 1, 3)]?.settlements.filter((s) => s.status === 'active') ?? [];
  if (base.length === 0) return [];
  const names = ['Aldric', 'Seraphina', 'Korvan', 'Lyra', 'Thalion', 'Maren', 'Orin', 'Elowen', 'Dorgan', 'Isolde', 'Veyra', 'Garrick'];
  return names.map((name, i) => {
    const [cls, subs, saves, profs] = MOCK_CLASSES[i % MOCK_CLASSES.length];
    const st = base[i % base.length];
    const birth = Math.floor(rng() * years * 0.7);
    const lifespan = 45 + Math.floor(rng() * 55);
    const dead = birth + lifespan < years;
    const score = () => 8 + Math.floor(rng() * 11);
    const level = 3 + Math.floor(rng() * 12);
    return {
      id: 9000 + i,
      name,
      title: i % 3 === 0 ? `Ruler of ${st.name}` : `Adventurer of House ${st.house}`,
      house: st.house,
      race: 'Human',
      subrace: 'human',
      role: i % 3 === 0 ? 'RULER' : 'ADVENTURER',
      cls,
      subclass: subs[i % subs.length],
      level,
      abilities: { STR: score(), DEX: score(), CON: score(), INT: score(), WIS: score(), CHA: score() },
      proficiencies: profs,
      saves,
      profBonus: 2 + Math.floor((level - 1) / 4),
      rulerSkills: { stewardship: 40 + Math.floor(rng() * 40), diplomacy: 40 + Math.floor(rng() * 40), martial: 40 + Math.floor(rng() * 40), intrigue: 40 + Math.floor(rng() * 40), learning: 40 + Math.floor(rng() * 40), craft: 40 + Math.floor(rng() * 40) },
      birthYear: birth,
      deathYear: dead ? birth + lifespan : null,
      deathCause: dead ? 'old age' : null,
      alive: !dead,
      settlementId: st.id,
      settlementName: st.name,
      renown: Math.round((1200 - i * 80) * (0.8 + rng() * 0.4)),
      flags: i === 1 ? ['Chosen'] : [],
      traits: { courage: 0.6, cunning: 0.5 },
      personality: 'Balanced',
      eventIds: [],
    };
  });
}

const HOUSE_POOL = [
  'Wyrmhaven',
  'Ashcrest',
  'Stormvale',
  'Embercrown',
  'Highfang',
  'Ravenwatch',
  'Dawnspire',
  'Ironkeep',
  'Drakebane',
  'Silverbrook',
];

const RULER_POOL = [
  'Quillan', 'Daria', 'Caelum', 'Seraphina', 'Alaric', 'Lyra',
  'Rowan', 'Freya', 'Baelen', 'Maren', 'Ulric', 'Talia',
  'Evander', 'Kira', 'Soren', 'Valeria', 'Garrick', 'Elowen',
];

const SITE_TEMPLATES: Omit<RegionSite, 'id'>[] = [
  { name: 'Wreckfall Haven', biome: 'Safe Coast', x: 13, y: 50, isDangerZone: false },
  { name: 'Saltbay', biome: 'Safe Coast', x: 18, y: 24, isDangerZone: false },
  { name: 'Tideport', biome: 'Safe Coast', x: 16, y: 76, isDangerZone: false },
  { name: 'Elderglade', biome: 'Ancient Forest', x: 31, y: 36, isDangerZone: false },
  { name: 'Mossbough', biome: 'Ancient Forest', x: 34, y: 66, isDangerZone: false },
  { name: 'Whisperhold', biome: 'Ancient Forest', x: 40, y: 18, isDangerZone: false },
  { name: 'Aetherwatch', biome: 'Mystic Highlands', x: 44, y: 50, isDangerZone: false },
  { name: 'Silvertor', biome: 'Mystic Highlands', x: 47, y: 78, isDangerZone: false },
  { name: 'Starheights', biome: 'Mystic Highlands', x: 54, y: 31, isDangerZone: true },
  { name: 'Lostarch', biome: 'Sunken Ruins', x: 63, y: 58, isDangerZone: true },
  { name: 'Hollowcitadel', biome: 'Sunken Ruins', x: 67, y: 24, isDangerZone: true },
  { name: 'Relicvault', biome: 'Sunken Ruins', x: 69, y: 80, isDangerZone: true },
  { name: 'Cindermaw', biome: 'Dragon Peaks', x: 82, y: 42, isDangerZone: true },
  { name: 'Scorchpeak', biome: 'Dragon Peaks', x: 85, y: 67, isDangerZone: true },
  { name: 'Ashcrucible', biome: 'Dragon Peaks', x: 88, y: 21, isDangerZone: true },
];

/**
 * Deterministic 1,000-year mock history generator so the visualizer is immediately playable
 * before importing a real 10,000-year SQLite or JSON simulation file.
 */
export function generateMockDataset(seed = 1042, years = 1000): SimulationDataset {
  const rng = mulberry32(seed);
  const dangerCorridorX = 52;
  const pick = <T,>(arr: T[]): T => arr[Math.floor(rng() * arr.length)];

  const regions: RegionSite[] = SITE_TEMPLATES.map((t, idx) => ({
    id: idx + 1,
    name: t.name,
    biome: t.biome,
    x: Number((t.x + (rng() - 0.5) * 3.5).toFixed(1)),
    y: Number((t.y + (rng() - 0.5) * 4.0).toFixed(1)),
    isDangerZone: t.isDangerZone,
  }));

  interface LiveTown {
    id: number;
    region: RegionSite;
    population: number;
    house: string;
    ruler: string;
    tech: number;
    status: 'active' | 'destroyed';
    destroyedYear: number | null;
  }

  let nextTownId = 1;
  let nextEventId = 1;
  const towns: LiveTown[] = [];
  const events: HistoryEvent[] = [];
  const snapshots: SnapshotFrame[] = [];
  const bondedHouses = new Set<string>();
  const everBonded = new Set<string>();
  let dragonPop = 34;

  const pushEvent = (
    year: number,
    eventType: string,
    impactScore: number,
    settlementId: number | null,
    summary: string,
  ) => {
    events.push({
      id: nextEventId++,
      year,
      eventType,
      category: mapRawEventTypeToCategory(eventType),
      impactScore,
      actorIds: [],
      settlementId,
      houseHint: extractHouseHint(summary),
      summary,
    });
  };

  // Year 1 Founding
  const startHouse = HOUSE_POOL[0];
  const startRuler = pick(RULER_POOL);
  const firstTown: LiveTown = {
    id: nextTownId++,
    region: regions[0],
    population: 100,
    house: startHouse,
    ruler: startRuler,
    tech: 1.0,
    status: 'active',
    destroyedYear: null,
  };
  towns.push(firstTown);
  pushEvent(
    1,
    'LANDING_FOUNDED',
    9,
    firstTown.id,
    `100 shipwreck survivors led by ${startRuler} of House ${startHouse} founded ${firstTown.region.name} on the Safe Coast.`,
  );

  const captureFrame = (year: number, migrationYear: boolean) => {
    const active = towns.filter((t) => t.status === 'active');
    const totalPop = active.reduce((acc, t) => acc + t.population, 0);
    const avgTech = active.length
      ? Number((active.reduce((acc, t) => acc + t.tech, 0) / active.length).toFixed(2))
      : 0;

    const frameSettlements: SettlementFrame[] = towns
      .filter((t) => t.status === 'active' || (t.destroyedYear !== null && year - t.destroyedYear <= 70))
      .map((t) => ({
        id: t.id,
        name: t.region.name,
        x: t.region.x,
        y: t.region.y,
        population: t.status === 'active' ? t.population : 0,
        house: t.house,
        ruler: t.ruler,
        tech: Number(t.tech.toFixed(2)),
        biome: t.region.biome,
        danger: t.region.isDangerZone,
        shielded: t.status === 'active' && bondedHouses.has(t.house),
        status: t.status,
      }));

    snapshots.push({
      year,
      totalPopulation: totalPop,
      activeSettlements: active.length,
      avgTechLevel: avgTech,
      dragonbondHouses: bondedHouses.size,
      dragonPopulation: dragonPop,
      migrationYear,
      settlements: frameSettlements,
    });
  };

  captureFrame(0, false);

  for (let year = 1; year <= years; year++) {
    const active = towns.filter((t) => t.status === 'active');

    // Growth & tech progression
    for (const t of active) {
      const cap = (t.region.isDangerZone ? 2400 : 2800) * (1 + 0.25 * t.tech);
      const headroom = Math.max(0, 1 - t.population / cap);
      const delta = Math.max(1, Math.round(t.population * (0.012 + 0.025 * headroom) * (0.85 + rng() * 0.3)));
      t.population = Math.min(Math.round(cap), t.population + delta);
      t.tech = Math.min(9.5, t.tech + (t.region.isDangerZone ? 0.008 : 0.004) * (0.7 + rng() * 0.6));
    }

    // Dragon brood dynamics
    if (bondedHouses.size > 0) {
      dragonPop = Math.max(16, dragonPop + (rng() < 0.55 ? -1 : 0));
    } else {
      const boost = year % 60 >= 44 ? 2 : 1;
      dragonPop = Math.min(130, Math.max(20, dragonPop + Math.floor(rng() * (boost + 2)) - 1));
    }

    // Periodic colonization of unsettled sites
    if (year % 22 === 0 && active.length < 13) {
      const occupiedRegions = new Set(active.map((t) => t.region.id));
      const candidates = regions.filter((r) => !occupiedRegions.has(r.id));
      if (candidates.length > 0 && active.length > 0) {
        const origin = pick(active);
        const dest = candidates[Math.min(candidates.length - 1, Math.floor(rng() * Math.min(candidates.length, 6)))];
        const house = rng() < 0.55 ? origin.house : pick(HOUSE_POOL);
        const ruler = pick(RULER_POOL);
        const settlers = Math.min(160, Math.max(60, Math.round(origin.population * 0.18)));
        origin.population = Math.max(50, origin.population - settlers);
        const col: LiveTown = {
          id: nextTownId++,
          region: dest,
          population: settlers,
          house,
          ruler,
          tech: Math.max(1, origin.tech * 0.9),
          status: 'active',
          destroyedYear: null,
        };
        towns.push(col);
        pushEvent(
          year,
          'COLONY_FOUNDED',
          dest.biome === 'Dragon Peaks' ? 8 : dest.isDangerZone ? 7 : 6,
          col.id,
          `Expedition from ${origin.region.name} founded ${dest.name} (${dest.biome}), led by ${ruler} of House ${house}.`,
        );
      }
    }

    // Rare Dragonbond forging in danger zones
    if (year >= 140 && year % 35 === 0 && bondedHouses.size === 0) {
      const eastern = active.filter((t) => t.region.isDangerZone && t.population >= 120);
      if (eastern.length > 0) {
        const heroTown = pick(eastern);
        if (rng() < 0.34) {
          bondedHouses.add(heroTown.house);
          everBonded.add(heroTown.house);
          heroTown.tech = Math.min(9.5, heroTown.tech + 0.6);
          pushEvent(
            year,
            'DRAGONBOND_FORGED',
            10,
            heroTown.id,
            `TURNING POINT: ${heroTown.ruler} of House ${heroTown.house} tamed a mountain wyrm above ${heroTown.region.name}, forging a bloodline Dragonbond.`,
          );
        } else {
          const oldRuler = heroTown.ruler;
          heroTown.ruler = pick(RULER_POOL);
          heroTown.population = Math.max(40, Math.round(heroTown.population * 0.9));
          pushEvent(
            year,
            'DRAGONBOND_FAILED',
            8,
            heroTown.id,
            `${oldRuler} of House ${heroTown.house} perished in dragonfire attempting to forge a Dragonbond outside ${heroTown.region.name}.`,
          );
        }
      }
    }

    // Occasional Dragonbond extinction after a dramatic multi-century reign
    if (bondedHouses.size > 0 && year % 175 === 0 && rng() < 0.65) {
      const fallenHouse = Array.from(bondedHouses)[0];
      bondedHouses.delete(fallenHouse);
      for (const t of active) {
        if (t.house === fallenHouse) {
          t.house = pick(HOUSE_POOL.filter((h) => h !== fallenHouse));
          t.ruler = pick(RULER_POOL);
        }
      }
      pushEvent(
        year,
        'DRAGONBOND_LOST',
        10,
        null,
        `END OF AN ERA: House ${fallenHouse} went extinct. Their Dragonbond died with the bloodline, leaving the eastern corridor exposed.`,
      );
    }

    // Inter-settlement war or alliance
    if (year % 47 === 0 && active.length >= 3) {
      const atk = pick(active);
      const others = active.filter((t) => t.id !== atk.id);
      const def = pick(others);
      if (rng() < 0.58) {
        const defLoss = Math.round(def.population * 0.22);
        def.population = Math.max(40, def.population - defLoss);
        def.house = atk.house;
        def.ruler = pick(RULER_POOL);
        pushEvent(
          year,
          'SETTLEMENT_CONQUERED',
          bondedHouses.has(atk.house) ? 9 : 8,
          def.id,
          `${atk.ruler} of House ${atk.house} marched from ${atk.region.name} and conquered ${def.region.name}, installing ${def.ruler} as governor.`,
        );
      } else {
        pushEvent(
          year,
          'ALLIANCE_FORMED',
          5,
          atk.id,
          `${atk.region.name} (House ${atk.house}) signed a coastal trade pact with ${def.region.name} (House ${def.house}).`,
        );
      }
    }

    // Succession / Arcane milestones
    if (year % 53 === 0 && active.length > 0) {
      const t = pick(active);
      const nextRuler = pick(RULER_POOL);
      t.ruler = nextRuler;
      pushEvent(
        year,
        'SUCCESSION',
        bondedHouses.has(t.house) ? 7 : 4,
        t.id,
        `${nextRuler} ascended to lead ${t.region.name}, carrying forward the lineage of House ${t.house}.`,
      );
    }

    if (year % 78 === 0 && active.length > 0) {
      const t = pick(active);
      t.tech = Math.min(9.5, t.tech + 0.45);
      pushEvent(
        year,
        'ARCANE_BREAKTHROUGH',
        7,
        t.id,
        `Scholars in ${t.region.name} under ${t.ruler} (House ${t.house}) uncovered Tier ${Math.floor(t.tech)} arcane lore.`,
      );
    }

    // 60-year Great Dragon Migration & 300-year Elder Wyrm Surge
    let migrationYear = false;
    if (year % 60 === 0) {
      migrationYear = true;
      const elderSurge = year % 300 === 0 && bondedHouses.size === 0;
      dragonPop = Math.min(155, dragonPop + (bondedHouses.size > 0 ? 8 : 24));
      const targets = elderSurge ? active : active.filter((t) => t.region.isDangerZone);
      let razed = 0;
      let warded = 0;

      if (elderSurge && targets.length > 0) {
        pushEvent(
          year,
          'ELDER_WYRM_SURGE',
          9,
          null,
          `With no Dragonbound house guarding the eastern peaks in year ${year}, an Elder Wyrm Surge spilled westward across the continent.`,
        );
      }

      for (const t of targets) {
        if (bondedHouses.has(t.house)) {
          warded++;
          pushEvent(
            year,
            'DRAGON_MIGRATION_WARDED',
            8,
            t.id,
            `House ${t.house} invoked its Dragonbond under ${t.ruler}, turning the Great Dragon Migration away from ${t.region.name}.`,
          );
          continue;
        }
        const burnFrac = t.region.isDangerZone ? 0.52 + rng() * 0.35 : 0.28 + rng() * 0.2;
        const losses = Math.round(t.population * burnFrac);
        t.population = Math.max(0, t.population - losses);
        if (t.population < 85 && active.length - razed > 2) {
          t.status = 'destroyed';
          t.population = 0;
          t.destroyedYear = year;
          razed++;
          pushEvent(
            year,
            'SETTLEMENT_RAZED',
            9,
            t.id,
            `${t.region.name} (${t.region.biome}) fell to the Great Dragon Migration and was reduced to ruins.`,
          );
        } else {
          pushEvent(
            year,
            'DRAGON_MIGRATION_BURN',
            8,
            t.id,
            `Migrating dragons scorched ${t.region.name}, killing ${losses.toLocaleString()} inhabitants.`,
          );
        }
      }

      pushEvent(
        year,
        'DRAGON_MIGRATION',
        razed > 0 || elderSurge ? 8 : 6,
        null,
        `Year ${year} Great Dragon Migration concluded: ${warded} shielded by Dragonbonds, ${razed} razed.`,
      );
    }

    if (year % 10 === 0 || migrationYear || year === years) {
      if (snapshots[snapshots.length - 1]?.year !== year) {
        captureFrame(year, migrationYear);
      }
    }
  }

  return finalizeDataset({
    metadata: {
      width: 100,
      height: 100,
      seed,
      years,
      outcome: 'SURVIVED',
      dangerCorridorX,
      sourceLabel: `Built-in 1,000-Year Mock World (Seed ${seed})`,
      everBondedHouses: Array.from(everBonded),
      biomeGrid: buildMockGrid(seed, regions),
      notables: buildMockNotables(seed, snapshots, years),
    },
    regions,
    snapshots,
    events,
  });
}

const MOCK_SIZE = 100;

/** A small deterministic continent + islets so the mock world renders like a real export. */
function buildMockGrid(seed: number, sites: RegionSite[]): BiomeGridData {
  const W = MOCK_SIZE;
  const H = MOCK_SIZE;
  const land = new Uint8Array(W * H);
  const elev = new Float32Array(W * H);
  const n = (x: number, y: number, f: number) => valueNoise(x, y, f, seed);
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      const dx = (x - 50) / 44;
      const dy = (y - 50) / 43;
      const d = Math.sqrt(dx * dx + dy * dy);
      const wobble = (n(x, y, 0.08) - 0.5) * 0.45 + (n(x, y, 0.2) - 0.5) * 0.18;
      const islet = Math.hypot(x - 7, y - 91) < 4.5 + n(x, y, 0.3) * 2 || Math.hypot(x - 94, y - 92) < 3.5 + n(x, y, 0.3) * 2;
      land[y * W + x] = d + wobble < 0.93 || islet ? 1 : 0;
    }
  }
  for (const s of sites) {
    for (let y = Math.floor(s.y) - 4; y <= s.y + 4; y++) {
      for (let x = Math.floor(s.x) - 4; x <= s.x + 4; x++) {
        if (x >= 0 && y >= 0 && x < W && y < H && Math.hypot(x - s.x, y - s.y) <= 4) land[y * W + x] = 1;
      }
    }
  }
  const isLand = (x: number, y: number) => x >= 0 && y >= 0 && x < W && y < H && land[y * W + x] === 1;

  const B36 = '0123456789abcdefghijklmnopqrstuvwxyz';
  const rows: string[] = [];
  const elevationRows: string[] = [];
  const landformRows: string[] = [];
  for (let y = 0; y < H; y++) {
    let r = '';
    let er = '';
    let lr = '';
    for (let x = 0; x < W; x++) {
      if (!isLand(x, y)) {
        r += '~';
        er += '0';
        lr += 'O';
        continue;
      }
      const e = Math.max(0.05, Math.min(1, 0.22 + 0.55 * (x / W) ** 1.6 + (n(x, y, 0.12) - 0.5) * 0.45));
      elev[y * W + x] = e;
      const coast = !isLand(x + 1, y) || !isLand(x - 1, y) || !isLand(x, y + 1) || !isLand(x, y - 1);
      // Warp the biome bands so they meander instead of running in straight columns.
      const wx = x + (n(x, y + 200, 0.06) - 0.5) * 18;
      let b = '.';
      if (y < 12 + n(x, 0, 0.1) * 6 || y > 88 - n(x, 9, 0.1) * 6) b = 'T';
      else if (wx >= 76) b = 'V';
      else if (wx >= 60) b = 'U';
      else if (wx >= 22 && wx < 44 && n(x, y, 0.1) > 0.3) b = 'F';
      if (coast && x < 52 && b !== 'T') b = 'C';
      if (wx >= 60 && wx < 76 && n(x + 300, y, 0.15) > 0.72) b = 'X';
      r += b;
      er += B36[Math.round(e * 35)];
      lr += e > 0.76 ? 'M' : e > 0.6 ? 'H' : 'P';
    }
    rows.push(r);
    elevationRows.push(er);
    landformRows.push(lr);
  }

  // Label connected land masses as continents (4-connected flood fill).
  const cont = new Int16Array(W * H);
  const continents: NonNullable<BiomeGridData['continents']> = [];
  for (let i = 0; i < W * H; i++) {
    if (!land[i] || cont[i]) continue;
    const id = continents.length + 1;
    const stack = [i];
    cont[i] = id;
    let count = 0;
    let cx = 0;
    let cy = 0;
    while (stack.length) {
      const k = stack.pop()!;
      const x = k % W;
      const y = (k - x) / W;
      count++;
      cx += x;
      cy += y;
      for (const [nx, ny] of [[x + 1, y], [x - 1, y], [x, y + 1], [x, y - 1]]) {
        const j = ny * W + nx;
        if (isLand(nx, ny) && !cont[j]) {
          cont[j] = id;
          stack.push(j);
        }
      }
    }
    continents.push({
      id,
      name: '',
      tileCount: count,
      centroid: [Number((cx / count).toFixed(1)), Number((cy / count).toFixed(1))],
      isIslet: count < 40,
    });
  }
  const isleNames = ['Gullmere Isle', 'Emberstep Isle', 'Saltmarch Isle', 'Wyrmrest Isle'];
  [...continents]
    .sort((a, b) => b.tileCount - a.tileCount)
    .forEach((c, i) => {
      c.name = i === 0 ? 'The Dragon Continent' : isleNames[i - 1] ?? `Isle ${c.id}`;
    });
  const continentRows = Array.from({ length: H }, (_, y) =>
    Array.from({ length: W }, (_, x) => B36[Math.min(35, cont[y * W + x])]).join(''),
  );

  // Rivers run west from the highlands, wiggling, until they reach the sea.
  const rivers: NonNullable<BiomeGridData['rivers']> = [];
  const riverSeeds: Array<[string, number, number]> = [
    ['Silverrun', 47, 44],
    ['Mossflow', 40, 70],
    ['Thornwater', 44, 22],
  ];
  riverSeeds.forEach(([name, x0, y0], i) => {
    const pts: Array<[number, number]> = [];
    let x = x0;
    let y = y0;
    while (isLand(x, y) && pts.length < 60) {
      pts.push([x, y]);
      x -= 1;
      y += Math.round((n(x, y + i * 50, 0.25) - 0.5) * 2.4);
    }
    pts.push([x, y]);
    rivers.push({ id: i + 1, name, discharge: 6 + i * 3, hasDelta: false, points: pts });
  });

  return {
    width: W,
    height: H,
    rows,
    legend: { '~': 'OCEAN', '.': 'PLAINS', F: 'FOREST', V: 'VOLCANIC', T: 'TUNDRA', C: 'COASTAL', U: 'UNDERGROUND', X: 'CORRUPTED_WASTELAND' },
    continentRows,
    continents,
    seaLanes: [],
    rivers,
    lakes: [{ id: 1, name: 'Mirrormere', center: [36, 52], tileCount: 6 }],
    canonFeatures: [{ id: 'mock:spine', name: 'The Dragonspine', x: 84, y: 45, radius: 6, biome: 'VOLCANIC' }],
    elevationRows,
    landformRows,
  };
}
