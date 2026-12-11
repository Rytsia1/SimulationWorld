import { finalizeDataset } from './timelineIndex';
import { CORRIDOR_FRACTION, DEFAULT_MAP_SIZE } from '../map/geometry';
import {
  extractHouseHint,
  mapRawEventTypeToCategory,
  type ActiveMigrationFrame,
  type ActivePartyFrame,
  type ActiveQuestFrame,
  type ActiveJourneyFrame,
  type ActiveTradeRouteFrame,
  type AncientSettlementSite,
  type FactionRelationFrame,
  type AncientCivilizationSummary,
  type ArcaneOrderSummary,
  type ArtifactBadge,
  type ArtifactBiography,
  type BiomeGridData,
  type CelestialHostInfo,
  type CultureProfile,
  type DeadMagicZoneSite,
  type DeitySummary,
  type GreatWonderInfo,
  type GuildBadge,
  type GuildProfile,
  type HistoricalAge,
  type HistoricalConsequenceInfo,
  type HistoricalMemoryInfo,
  type HistoryEvent,
  type HunterOrderInfo,
  type InfernalPactInfo,
  type InstitutionInfo,
  type LeyLineData,
  type LeyNexusData,
  type LivingDungeonFrame,
  type LycanPackInfo,
  type MagicalDiscoveryInfo,
  type MapLandmarkInfo,
  type MercenaryCompanyInfo,
  type MultilateralTreatyInfo,
  type NobleHouseSummary,
  type NotableInfo,
  type PirateHavenInfo,
  type PlanarLordInfo,
  type RegionSite,
  type SoulContractInfo,
  type TerrainScarInfo,
  type FactionInfo,
  type LanguageInfo,
  type RiftSite,
  type SettlementFrame,
  type SimulationDataset,
  type SnapshotFrame,
  type UrbanDistrictInfo,
  type VampireCovenInfo,
  type WarInfo,
  type WildMagicZoneSite,
  type WorldCouncilInfo,
} from './types';

interface RawJsonBundle {
  metadata?: {
    width?: number;
    height?: number;
    seed?: number;
    years?: number;
    outcome?: string;
    dangerCorridorX?: number;
    danger_corridor_x?: number;
    everBondedHouses?: string[];
    biomeGrid?: BiomeGridData | null;
    rifts?: RiftSite[];
    deadMagicZones?: DeadMagicZoneSite[];
    artifacts?: ArtifactBiography[];
    pantheon?: DeitySummary[];
    leyLines?: LeyLineData[];
    leyNexuses?: LeyNexusData[];
    wildMagicZones?: WildMagicZoneSite[];
    arcaneOrders?: ArcaneOrderSummary[];
    guilds?: GuildProfile[];
    notables?: NotableInfo[];
    factions?: FactionInfo[];
    wars?: WarInfo[];
    languages?: LanguageInfo[];
    nobleHouses?: NobleHouseSummary[];
    ancientCivilizations?: AncientCivilizationSummary[];
    ancientSettlements?: AncientSettlementSite[];
    institutions?: InstitutionInfo[];
    discoveries?: MagicalDiscoveryInfo[];
    memories?: HistoricalMemoryInfo[];
    consequences?: HistoricalConsequenceInfo[];
    urbanDistricts?: UrbanDistrictInfo[];
    planarLords?: PlanarLordInfo[];
    soulContracts?: SoulContractInfo[];
    celestialHosts?: CelestialHostInfo[];
    infernalPacts?: InfernalPactInfo[];
    pirateHavens?: PirateHavenInfo[];
    mercenaryCompanies?: MercenaryCompanyInfo[];
    greatWonders?: GreatWonderInfo[];
    worldCouncils?: WorldCouncilInfo[];
    multilateralTreaties?: MultilateralTreatyInfo[];
    vampireCovens?: VampireCovenInfo[];
    lycanPacks?: LycanPackInfo[];
    hunterOrders?: HunterOrderInfo[];
    terrainScars?: TerrainScarInfo[];
    mapLandmarks?: MapLandmarkInfo[];
    cultures?: CultureProfile[];
    ages?: HistoricalAge[];
  };
  regions?: Array<{
    id: number;
    name: string;
    biome?: string;
    x: number;
    y: number;
    isDangerZone?: boolean;
    is_danger_zone?: boolean;
  }>;
  snapshots?: Array<{
    year: number;
    totalPopulation?: number;
    total_population?: number;
    activeSettlements?: number;
    active_settlements?: number;
    avgTechLevel?: number;
    avg_tech_level?: number;
    dragonbondHouses?: number;
    dragonbond_houses?: number;
    dragonPopulation?: number;
    dragon_population?: number;
    weaveStability?: number;
    weave_stability?: number;
    spellplagueActive?: boolean;
    spellplague_active?: boolean;
    migrationYear?: boolean;
    migration_year?: boolean;
    activeParties?: ActivePartyFrame[];
    activeQuests?: ActiveQuestFrame[];
    activeTradeRoutes?: ActiveTradeRouteFrame[];
    activeJourneys?: ActiveJourneyFrame[];
    factionRelations?: FactionRelationFrame[];
    livingDungeons?: LivingDungeonFrame[];
    activeMigrations?: ActiveMigrationFrame[];
    settlements?: Array<{
      id: number;
      name: string;
      x: number;
      y: number;
      population: number;
      house?: string;
      faction?: string;
      ruler?: string;
      tech?: number;
      biome?: string;
      danger?: boolean;
      shielded?: boolean;
      status?: string;
      hasArchive?: boolean;
      knownTechsCount?: number;
      race?: string;
      subrace?: string;
      isLichRuled?: boolean;
      undeadRatio?: number;
      shadowCells?: string[];
      rulerId?: number | null;
      rulerClass?: string;
      rulerLevel?: number;
      artifacts?: ArtifactBadge[];
      tradeImports?: string[];
      tradeExports?: string[];
      tradeShockYears?: number;
      tradeUnrest?: number;
      dominantFaithId?: string | null;
      faithSect?: string | null;
      faithDevotion?: number;
      isApocalypticCult?: boolean;
      apocalypticCultName?: string | null;
      arcaneLevel?: number;
      leyFlux?: number;
      academyName?: string | null;
      arcaneOrderName?: string | null;
      hasMythal?: boolean;
      mythalName?: string | null;
      guilds?: GuildBadge[];
      urbanTier?: string;
      buildings?: string[];
      regentName?: string | null;
      regentHouse?: string | null;
      marriedHouses?: string[];
      rivalHouses?: string[];
      claimsCount?: number;
      diaspora?: Record<string, number>;
      culturalDiversity?: number;
      refugeeStrainYears?: number;
      ancientSecrets?: string[];
      decipheredLanguages?: string[];
      civicTraditions?: string[];
      lastFestival?: string | null;
      cultureId?: string | null;
      cultureName?: string | null;
      wonderName?: string | null;
      wonderArchetype?: string | null;
      wonderStatus?: string | null;
      wonderProgress?: number;
      activeTreatiesCount?: number;
      isRogueState?: boolean;
      hostedCouncilName?: string | null;
      isNightCourt?: boolean;
      lycanOutbreak?: boolean;
      isLycanHold?: boolean;
      hunterOrderName?: string | null;
      rulerAffliction?: string | null;
      rulerAfflictionHidden?: boolean;
    }>;
  }>;
  events?: Array<{
    id?: number;
    year: number;
    event_type?: string;
    eventType?: string;
    impact_score?: number;
    impactScore?: number;
    actor_ids?: number[];
    actorIds?: number[];
    settlement_id?: number | null;
    settlementId?: number | null;
    summary: string;
    cause_event_id?: number | null;
    causeEventId?: number | null;
    root_event_id?: number | null;
    rootEventId?: number | null;
    cause_relation?: string | null;
    causeRelation?: string | null;
  }>;
}

/**
 * Parses either a unified JSON simulation bundle or a raw events JSONL stream.
 */
export function parseJsonOrJsonl(text: string, filename: string): SimulationDataset {
  const trimmed = text.trim();
  if (!trimmed) {
    throw new Error('The uploaded file is empty.');
  }

  // Unified JSON object
  if (trimmed.startsWith('{') && trimmed.endsWith('}')) {
    try {
      const parsed = JSON.parse(trimmed) as RawJsonBundle;
      if (parsed.snapshots || parsed.events) {
        return convertJsonBundle(parsed, filename);
      }
    } catch {
      // Fall through to JSONL parsing if multiple JSON objects are stacked line-by-line
    }
  }

  // JSONL fallback (line-delimited EventLog objects, e.g. sim_seed42_10000y_events.jsonl)
  const lines = trimmed.split(/\r?\n/).filter((line) => line.trim().length > 0);
  const events: HistoryEvent[] = [];
  let maxYear = 1;

  for (let i = 0; i < lines.length; i++) {
    let obj: Record<string, unknown>;
    try {
      obj = JSON.parse(lines[i]) as Record<string, unknown>;
    } catch {
      throw new Error(`Invalid JSON syntax on line ${i + 1} of ${filename}.`);
    }
    const yr = Number(obj.year ?? 1);
    maxYear = Math.max(maxYear, yr);
    const rawType = String(obj.event_type ?? obj.eventType ?? 'DECISION');
    const summary = String(obj.summary ?? '');
    events.push({
      id: obj.id !== undefined && obj.id !== null ? Number(obj.id) : i + 1,
      year: yr,
      eventType: rawType,
      category: mapRawEventTypeToCategory(rawType),
      impactScore: Number(obj.impact_score ?? obj.impactScore ?? 5),
      actorIds: Array.isArray(obj.actor_ids) ? (obj.actor_ids as number[]) : [],
      settlementId: obj.settlement_id !== undefined && obj.settlement_id !== null ? Number(obj.settlement_id) : null,
      houseHint: extractHouseHint(summary),
      summary,
      causeEventId:
        obj.cause_event_id !== undefined && obj.cause_event_id !== null
          ? Number(obj.cause_event_id)
          : obj.causeEventId !== undefined && obj.causeEventId !== null
            ? Number(obj.causeEventId)
            : null,
      rootEventId:
        obj.root_event_id !== undefined && obj.root_event_id !== null
          ? Number(obj.root_event_id)
          : obj.rootEventId !== undefined && obj.rootEventId !== null
            ? Number(obj.rootEventId)
            : null,
      causeRelation:
        typeof obj.cause_relation === 'string'
          ? obj.cause_relation
          : typeof obj.causeRelation === 'string'
            ? obj.causeRelation
            : null,
    });
  }

  if (events.length === 0) {
    throw new Error('No recognizable simulation events or snapshots found in file.');
  }

  // Build synthetic map coordinates from settlement IDs referenced in JSONL so map still visualizes
  const settlementIds = Array.from(
    new Set(events.map((e) => e.settlementId).filter((id): id is number => id !== null)),
  ).sort((a, b) => a - b);

  const syntheticRegions: RegionSite[] = settlementIds.map((sid, idx) => {
    const angle = (idx / Math.max(1, settlementIds.length)) * Math.PI * 1.8;
    const x = Number((18 + ((sid * 17) % 72)).toFixed(1));
    const y = Number((50 + Math.sin(angle) * 34).toFixed(1));
    return {
      id: sid,
      name: `Settlement #${sid}`,
      biome: x >= 52 ? 'Dragon Peaks' : 'Safe Coast',
      x,
      y,
      isDangerZone: x >= 52,
    };
  });

  const step = Math.max(10, Math.floor(maxYear / 200));
  const snapshots: SnapshotFrame[] = [];
  for (let yr = 0; yr <= maxYear; yr += step) {
    const seenIds = new Set(
      events.filter((e) => e.year <= yr && e.settlementId !== null).map((e) => e.settlementId as number),
    );
    const razedIds = new Set(
      events
        .filter((e) => e.year <= yr && e.eventType.includes('RAZED') && e.settlementId !== null)
        .map((e) => e.settlementId as number),
    );
    const settlements: SettlementFrame[] = syntheticRegions
      .filter((r) => seenIds.has(r.id))
      .map((r) => ({
        id: r.id,
        name: r.name,
        x: r.x,
        y: r.y,
        population: razedIds.has(r.id) ? 0 : 400,
        house: 'Chronicle',
        ruler: 'Unknown',
        tech: 1.0,
        biome: r.biome,
        danger: r.isDangerZone,
        shielded: false,
        status: razedIds.has(r.id) ? 'destroyed' : 'active',
      }));
    const activeCount = settlements.filter((s) => s.status === 'active').length;
    snapshots.push({
      year: yr,
      totalPopulation: activeCount * 400,
      activeSettlements: activeCount,
      avgTechLevel: 1.0,
      dragonbondHouses: 0,
      dragonPopulation: yr % 60 === 0 ? 75 : 35,
      migrationYear: yr > 0 && yr % 60 === 0,
      settlements,
    });
  }

  return finalizeDataset({
    metadata: {
      width: 100,
      height: 100,
      seed: 0,
      years: maxYear,
      outcome: 'EVENTS ONLY',
      dangerCorridorX: 52,
      sourceLabel: `${filename} (JSONL Events)`,
      everBondedHouses: [],
    },
    regions: syntheticRegions,
    snapshots,
    events,
  });
}

function convertJsonBundle(raw: RawJsonBundle, filename: string): SimulationDataset {
  const meta = raw.metadata ?? {};
  const regions: RegionSite[] = (raw.regions ?? []).map((r) => ({
    id: r.id,
    name: r.name,
    biome: r.biome ?? 'Unknown',
    x: r.x,
    y: r.y,
    isDangerZone: Boolean(r.isDangerZone ?? r.is_danger_zone ?? r.x >= 52),
  }));

  const snapshots: SnapshotFrame[] = (raw.snapshots ?? []).map((sn) => ({
    year: sn.year,
    totalPopulation: sn.totalPopulation ?? sn.total_population ?? 0,
    activeSettlements: sn.activeSettlements ?? sn.active_settlements ?? (sn.settlements?.length ?? 0),
    avgTechLevel: sn.avgTechLevel ?? sn.avg_tech_level ?? 1.0,
    dragonbondHouses: sn.dragonbondHouses ?? sn.dragonbond_houses ?? 0,
    dragonPopulation: sn.dragonPopulation ?? sn.dragon_population ?? 35,
    weaveStability: sn.weaveStability ?? sn.weave_stability ?? 100,
    spellplagueActive: Boolean(sn.spellplagueActive ?? sn.spellplague_active ?? false),
    migrationYear: Boolean(sn.migrationYear ?? sn.migration_year ?? false),
    activeParties: Array.isArray(sn.activeParties) ? sn.activeParties : [],
    activeQuests: Array.isArray(sn.activeQuests) ? sn.activeQuests : [],
    activeTradeRoutes: Array.isArray(sn.activeTradeRoutes) ? sn.activeTradeRoutes : [],
    activeJourneys: Array.isArray(sn.activeJourneys) ? sn.activeJourneys : [],
    factionRelations: Array.isArray(sn.factionRelations) ? sn.factionRelations : [],
    livingDungeons: Array.isArray(sn.livingDungeons) ? sn.livingDungeons : [],
    activeMigrations: Array.isArray(sn.activeMigrations) ? sn.activeMigrations : [],
    settlements: (sn.settlements ?? []).map((s) => ({
      id: s.id,
      name: s.name,
      x: s.x,
      y: s.y,
      population: s.population,
      house: s.house ?? s.faction ?? 'Unclaimed',
      ruler: s.ruler ?? 'Unknown',
      tech: s.tech ?? 1.0,
      biome: s.biome ?? 'Safe Coast',
      danger: Boolean(s.danger ?? s.x >= 52),
      shielded: Boolean(s.shielded ?? false),
      status: s.status === 'destroyed' ? 'destroyed' : 'active',
      faction: s.faction,
      hasArchive: s.hasArchive,
      knownTechsCount: s.knownTechsCount,
      race: s.race,
      subrace: s.subrace,
      isLichRuled: Boolean(s.isLichRuled ?? false),
      undeadRatio: s.undeadRatio ?? 0,
      shadowCells: Array.isArray(s.shadowCells) ? s.shadowCells : [],
      rulerId: s.rulerId ?? null,
      rulerClass: s.rulerClass,
      rulerLevel: s.rulerLevel,
      artifacts: Array.isArray(s.artifacts) ? s.artifacts : [],
      tradeImports: Array.isArray(s.tradeImports) ? s.tradeImports : [],
      tradeExports: Array.isArray(s.tradeExports) ? s.tradeExports : [],
      tradeShockYears: s.tradeShockYears ?? 0,
      tradeUnrest: s.tradeUnrest ?? 0,
      dominantFaithId: s.dominantFaithId ?? null,
      faithSect: s.faithSect ?? null,
      faithDevotion: s.faithDevotion ?? 0.65,
      isApocalypticCult: Boolean(s.isApocalypticCult ?? false),
      apocalypticCultName: s.apocalypticCultName ?? null,
      arcaneLevel: s.arcaneLevel ?? 0,
      leyFlux: s.leyFlux ?? 0,
      academyName: s.academyName ?? null,
      arcaneOrderName: s.arcaneOrderName ?? null,
      hasMythal: Boolean(s.hasMythal ?? false),
      mythalName: s.mythalName ?? null,
      guilds: Array.isArray(s.guilds) ? s.guilds : [],
      urbanTier: s.urbanTier ?? 'Hamlet',
      buildings: Array.isArray(s.buildings) ? s.buildings : [],
      regentName: s.regentName ?? null,
      regentHouse: s.regentHouse ?? null,
      marriedHouses: Array.isArray(s.marriedHouses) ? s.marriedHouses : [],
      rivalHouses: Array.isArray(s.rivalHouses) ? s.rivalHouses : [],
      claimsCount: s.claimsCount ?? 0,
      diaspora: s.diaspora && typeof s.diaspora === 'object' ? s.diaspora : {},
      culturalDiversity: s.culturalDiversity ?? 0,
      refugeeStrainYears: s.refugeeStrainYears ?? 0,
      ancientSecrets: Array.isArray(s.ancientSecrets) ? s.ancientSecrets : [],
      decipheredLanguages: Array.isArray(s.decipheredLanguages) ? s.decipheredLanguages : [],
      civicTraditions: Array.isArray(s.civicTraditions) ? s.civicTraditions : [],
      lastFestival: s.lastFestival ?? null,
      cultureId: s.cultureId ?? null,
      cultureName: s.cultureName ?? null,
      wonderName: s.wonderName ?? null,
      wonderArchetype: s.wonderArchetype ?? null,
      wonderStatus: s.wonderStatus ?? null,
      wonderProgress: s.wonderProgress ?? 0,
      activeTreatiesCount: s.activeTreatiesCount ?? 0,
      isRogueState: Boolean(s.isRogueState ?? false),
      hostedCouncilName: s.hostedCouncilName ?? null,
      isNightCourt: Boolean(s.isNightCourt ?? false),
      lycanOutbreak: Boolean(s.lycanOutbreak ?? false),
      isLycanHold: Boolean(s.isLycanHold ?? false),
      hunterOrderName: s.hunterOrderName ?? null,
      rulerAffliction: s.rulerAffliction ?? null,
      rulerAfflictionHidden: Boolean(s.rulerAfflictionHidden ?? false),
    })),
  }));

  const events: HistoryEvent[] = (raw.events ?? []).map((e, idx) => {
    const rawType = e.event_type ?? e.eventType ?? 'DECISION';
    return {
      id: e.id ?? idx + 1,
      year: e.year,
      eventType: rawType,
      category: mapRawEventTypeToCategory(rawType),
      impactScore: e.impact_score ?? e.impactScore ?? 5,
      actorIds: e.actor_ids ?? e.actorIds ?? [],
      settlementId: e.settlement_id ?? e.settlementId ?? null,
      houseHint: extractHouseHint(e.summary),
      summary: e.summary,
      causeEventId: e.causeEventId ?? e.cause_event_id ?? null,
      rootEventId: e.rootEventId ?? e.root_event_id ?? null,
      causeRelation: e.causeRelation ?? e.cause_relation ?? null,
    };
  });

  const maxYear =
    meta.years ??
    Math.max(
      snapshots[snapshots.length - 1]?.year ?? 0,
      events[events.length - 1]?.year ?? 0,
      1,
    );

  return finalizeDataset({
    metadata: {
      width: meta.width ?? meta.biomeGrid?.width ?? DEFAULT_MAP_SIZE,
      height: meta.height ?? meta.biomeGrid?.height ?? DEFAULT_MAP_SIZE,
      seed: meta.seed ?? 0,
      years: maxYear,
      outcome: meta.outcome ?? 'SURVIVED',
      dangerCorridorX: meta.dangerCorridorX ?? meta.danger_corridor_x ?? (meta.width ?? DEFAULT_MAP_SIZE) * CORRIDOR_FRACTION,
      sourceLabel: `${filename} (JSON)`,
      everBondedHouses: meta.everBondedHouses ?? [],
      biomeGrid: meta.biomeGrid ?? null,
      rifts: meta.rifts ?? [],
      deadMagicZones: meta.deadMagicZones ?? [],
      artifacts: meta.artifacts ?? [],
      pantheon: meta.pantheon ?? [],
      leyLines: meta.leyLines ?? [],
      leyNexuses: meta.leyNexuses ?? [],
      wildMagicZones: meta.wildMagicZones ?? [],
      arcaneOrders: meta.arcaneOrders ?? [],
      guilds: meta.guilds ?? [],
      notables: meta.notables ?? [],
      factions: meta.factions,
      wars: meta.wars,
      languages: meta.languages,
      nobleHouses: meta.nobleHouses ?? [],
      ancientCivilizations: meta.ancientCivilizations ?? [],
      ancientSettlements: meta.ancientSettlements ?? [],
      institutions: meta.institutions ?? [],
      discoveries: meta.discoveries ?? [],
      memories: meta.memories ?? [],
      consequences: meta.consequences ?? [],
      urbanDistricts: meta.urbanDistricts ?? [],
      planarLords: meta.planarLords ?? [],
      soulContracts: meta.soulContracts ?? [],
      celestialHosts: meta.celestialHosts ?? [],
      infernalPacts: meta.infernalPacts ?? [],
      pirateHavens: meta.pirateHavens ?? [],
      mercenaryCompanies: meta.mercenaryCompanies ?? [],
      greatWonders: meta.greatWonders ?? [],
      worldCouncils: meta.worldCouncils ?? [],
      multilateralTreaties: meta.multilateralTreaties ?? [],
      vampireCovens: meta.vampireCovens ?? [],
      lycanPacks: meta.lycanPacks ?? [],
      hunterOrders: meta.hunterOrders ?? [],
      terrainScars: meta.terrainScars ?? [],
      mapLandmarks: meta.mapLandmarks ?? [],
      cultures: meta.cultures ?? [],
      ages: meta.ages ?? [],
    },
    regions,
    snapshots,
    events,
  });
}
