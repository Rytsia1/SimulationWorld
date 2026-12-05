import initSqlJs, { type SqlJsStatic } from 'sql.js';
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
  type FactionRelationFrame,
  type AncientCivilizationSummary,
  type ArcaneOrderSummary,
  type ArtifactBadge,
  type ArtifactBiography,
  type BiomeGridData,
  type CultureProfile,
  type DeadMagicZoneSite,
  type DeitySummary,
  type GuildBadge,
  type GuildProfile,
  type HistoricalAge,
  type HistoryEvent,
  type LeyLineData,
  type LeyNexusData,
  type LivingDungeonFrame,
  type FactionInfo,
  type LanguageInfo,
  type NobleHouseSummary,
  type WarInfo,
  type NotableInfo,
  type RegionSite,
  type RiftSite,
  type SettlementFrame,
  type SimulationDataset,
  type SnapshotFrame,
  type WildMagicZoneSite,
} from './types';

let sqlPromise: Promise<SqlJsStatic> | null = null;

function getSqlJs(): Promise<SqlJsStatic> {
  if (!sqlPromise) {
    sqlPromise = initSqlJs({
      locateFile: () => '/sql-wasm.wasm',
    });
  }
  return sqlPromise;
}

function queryObjects(
  db: InstanceType<SqlJsStatic['Database']>,
  sql: string,
): Record<string, unknown>[] {
  const res = db.exec(sql);
  if (res.length === 0) return [];
  const { columns, values } = res[0];
  return values.map((row) => {
    const obj: Record<string, unknown> = {};
    for (let i = 0; i < columns.length; i++) {
      obj[columns[i]] = row[i];
    }
    return obj;
  });
}

function parseJsonSafe<T>(raw: unknown, fallback: T): T {
  if (raw === null || raw === undefined || raw === '') return fallback;
  try {
    return JSON.parse(String(raw)) as T;
  } catch {
    return fallback;
  }
}

/**
 * Loads a SimWorld SQLite (.db) file directly in the browser via sql.js WebAssembly,
 * achieving full feature parity with the Unified Web JSON bundle while remaining
 * backward-compatible with older .db files.
 */
export async function loadSqliteDatabase(
  buffer: ArrayBuffer,
  filename: string,
): Promise<SimulationDataset> {
  const SQL = await getSqlJs();
  const db = new SQL.Database(new Uint8Array(buffer));

  try {
    const tableRows = queryObjects(
      db,
      "SELECT name FROM sqlite_master WHERE type='table'",
    );
    const tables = new Set(tableRows.map((r) => String(r.name)));

    if (!tables.has('events') || !tables.has('snapshots')) {
      throw new Error(
        'This SQLite database does not contain SimWorld tables (events, snapshots).',
      );
    }

    // 1. Metadata (run_meta)
    const metaMap = new Map<string, unknown>();
    if (tables.has('run_meta')) {
      for (const row of queryObjects(db, 'SELECT key, value FROM run_meta')) {
        try {
          metaMap.set(String(row.key), JSON.parse(String(row.value)));
        } catch {
          metaMap.set(String(row.key), row.value);
        }
      }
    }

    // 2. Regions
    const regions: RegionSite[] = tables.has('regions')
      ? queryObjects(db, 'SELECT id, name, biome, x, y, is_danger_zone FROM regions ORDER BY id').map(
          (r) => ({
            id: Number(r.id),
            name: String(r.name),
            biome: String(r.biome),
            x: Number(r.x),
            y: Number(r.y),
            isDangerZone: Number(r.is_danger_zone) === 1,
          }),
        )
      : [];

    // 3. Per-settlement snapshots (full parity with jsonLoader.ts + legacy fallback)
    const byYear = new Map<number, SettlementFrame[]>();
    if (tables.has('settlement_snapshots')) {
      const ssCols = new Set(
        queryObjects(db, 'PRAGMA table_info(settlement_snapshots)').map((r) => String(r.name)),
      );
      const hasGrandCols = ssCols.has('faction_name') && ssCols.has('has_archive');
      const hasRaceCols = ssCols.has('race') && ssCols.has('subrace_id');
      const hasParityCols = ssCols.has('extra_json') && ssCols.has('urban_tier');

      const sRows = queryObjects(
        db,
        `SELECT year, settlement_id, name, x, y, population, house, ruler_name,
                tech_level, biome, is_danger_zone, dragon_shielded, status
                ${hasGrandCols ? ', faction_name, has_archive, known_techs_count' : ''}
                ${hasRaceCols ? ', race, subrace_id' : ''}
                ${hasParityCols ? ', urban_tier, dominant_faith_id, arcane_level, culture_id, culture_name, extra_json' : ''}
         FROM settlement_snapshots
         ORDER BY year ASC, settlement_id ASC`,
      );
      for (const r of sRows) {
        const yr = Number(r.year);
        let list = byYear.get(yr);
        if (!list) {
          list = [];
          byYear.set(yr, list);
        }
        const ex = hasParityCols
          ? parseJsonSafe<Record<string, unknown>>(r.extra_json, {})
          : {};

        list.push({
          id: Number(r.settlement_id),
          name: String(r.name),
          x: Number(r.x),
          y: Number(r.y),
          population: Number(r.population),
          house: String(r.house),
          ruler: String(r.ruler_name),
          tech: Number(r.tech_level),
          biome: String(r.biome),
          danger: Number(r.is_danger_zone) === 1,
          shielded: Number(r.dragon_shielded) === 1,
          status: String(r.status) === 'destroyed' ? 'destroyed' : 'active',
          faction: hasGrandCols ? String(r.faction_name ?? '') : undefined,
          hasArchive: hasGrandCols ? Number(r.has_archive ?? 0) === 1 : undefined,
          knownTechsCount: hasGrandCols ? Number(r.known_techs_count ?? 0) : undefined,
          race: hasRaceCols ? String(r.race ?? 'Human') : undefined,
          subrace: hasRaceCols ? String(r.subrace_id ?? 'human') : undefined,
          isLichRuled: Boolean(ex.isLichRuled ?? false),
          undeadRatio: typeof ex.undeadRatio === 'number' ? ex.undeadRatio : 0,
          shadowCells: Array.isArray(ex.shadowCells) ? (ex.shadowCells as string[]) : [],
          rulerId: typeof ex.rulerId === 'number' ? ex.rulerId : null,
          rulerClass: typeof ex.rulerClass === 'string' ? ex.rulerClass : 'Fighter',
          rulerLevel: typeof ex.rulerLevel === 'number' ? ex.rulerLevel : 3,
          artifacts: Array.isArray(ex.artifacts) ? (ex.artifacts as ArtifactBadge[]) : [],
          tradeImports: Array.isArray(ex.tradeImports) ? (ex.tradeImports as string[]) : [],
          tradeExports: Array.isArray(ex.tradeExports) ? (ex.tradeExports as string[]) : [],
          tradeShockYears: typeof ex.tradeShockYears === 'number' ? ex.tradeShockYears : 0,
          tradeUnrest: typeof ex.tradeUnrest === 'number' ? ex.tradeUnrest : 0,
          dominantFaithId: hasParityCols && r.dominant_faith_id !== null ? String(r.dominant_faith_id) : null,
          faithSect: typeof ex.faithSect === 'string' ? ex.faithSect : null,
          faithDevotion: typeof ex.faithDevotion === 'number' ? ex.faithDevotion : 0.65,
          isApocalypticCult: Boolean(ex.isApocalypticCult ?? false),
          apocalypticCultName: typeof ex.apocalypticCultName === 'string' ? ex.apocalypticCultName : null,
          arcaneLevel: hasParityCols ? Number(r.arcane_level ?? 0) : 0,
          leyFlux: typeof ex.leyFlux === 'number' ? ex.leyFlux : 0,
          academyName: typeof ex.academyName === 'string' ? ex.academyName : null,
          arcaneOrderName: typeof ex.arcaneOrderName === 'string' ? ex.arcaneOrderName : null,
          hasMythal: Boolean(ex.hasMythal ?? false),
          mythalName: typeof ex.mythalName === 'string' ? ex.mythalName : null,
          guilds: Array.isArray(ex.guilds) ? (ex.guilds as GuildBadge[]) : [],
          urbanTier: hasParityCols ? String(r.urban_tier ?? 'Hamlet') : 'Hamlet',
          buildings: Array.isArray(ex.buildings) ? (ex.buildings as string[]) : [],
          regentName: typeof ex.regentName === 'string' ? ex.regentName : null,
          regentHouse: typeof ex.regentHouse === 'string' ? ex.regentHouse : null,
          marriedHouses: Array.isArray(ex.marriedHouses) ? (ex.marriedHouses as string[]) : [],
          rivalHouses: Array.isArray(ex.rivalHouses) ? (ex.rivalHouses as string[]) : [],
          claimsCount: typeof ex.claimsCount === 'number' ? ex.claimsCount : 0,
          diaspora:
            ex.diaspora && typeof ex.diaspora === 'object'
              ? (ex.diaspora as Record<string, number>)
              : {},
          culturalDiversity: typeof ex.culturalDiversity === 'number' ? ex.culturalDiversity : 0,
          refugeeStrainYears: typeof ex.refugeeStrainYears === 'number' ? ex.refugeeStrainYears : 0,
          ancientSecrets: Array.isArray(ex.ancientSecrets) ? (ex.ancientSecrets as string[]) : [],
          decipheredLanguages: Array.isArray(ex.decipheredLanguages) ? (ex.decipheredLanguages as string[]) : [],
          civicTraditions: Array.isArray(ex.civicTraditions) ? (ex.civicTraditions as string[]) : [],
          lastFestival: typeof ex.lastFestival === 'string' ? ex.lastFestival : null,
          cultureId: hasParityCols && r.culture_id !== null ? String(r.culture_id) : null,
          cultureName: hasParityCols && r.culture_name !== null ? String(r.culture_name) : null,
        });
      }
    }

    // 4. Yearly snapshots (extended overlays + backward compatibility)
    const snapCols = new Set(
      queryObjects(db, 'PRAGMA table_info(snapshots)').map((r) => String(r.name)),
    );
    const hasDragonCol = snapCols.has('dragon_population');
    const hasOverlayCols = snapCols.has('weave_stability') && snapCols.has('active_parties_json');

    const rawSnaps = queryObjects(
      db,
      `SELECT year, total_population, active_settlements, avg_tech_level,
              dragonbond_houses, ${hasDragonCol ? 'dragon_population,' : ''} migration_year
              ${
                hasOverlayCols
                  ? ', weave_stability, spellplague_active, active_parties_json, active_quests_json, active_trade_routes_json, living_dungeons_json, active_migrations_json'
                  : ''
              }
       FROM snapshots ORDER BY year ASC`,
    );

    // Fallback for older .db files without settlement_snapshots
    let legacySettlements: Array<{
      id: number;
      name: string;
      x: number;
      y: number;
      population: number;
      house: string;
      ruler: string;
      tech: number;
      biome: string;
      danger: boolean;
      founded: number;
      destroyed: number | null;
    }> = [];
    if (!tables.has('settlement_snapshots') && tables.has('settlements')) {
      legacySettlements = queryObjects(
        db,
        `SELECT s.id, s.name, s.x, s.y, s.population, s.tech_level, s.biome,
                s.is_danger_zone, s.founded_year, s.destroyed_year,
                COALESCE(c.house, 'Unknown') AS house, COALESCE(c.name, 'Unknown') AS ruler
         FROM settlements s
         LEFT JOIN characters c ON s.ruler_id = c.id`,
      ).map((r) => ({
        id: Number(r.id),
        name: String(r.name),
        x: Number(r.x),
        y: Number(r.y),
        population: Math.max(120, Number(r.population)),
        house: String(r.house),
        ruler: String(r.ruler),
        tech: Number(r.tech_level),
        biome: String(r.biome),
        danger: Number(r.is_danger_zone) === 1,
        founded: Number(r.founded_year),
        destroyed: r.destroyed_year !== null ? Number(r.destroyed_year) : null,
      }));
    }

    const snapshots: SnapshotFrame[] = rawSnaps.map((r) => {
      const yr = Number(r.year);
      let settlements = byYear.get(yr);
      if (!settlements && legacySettlements.length > 0) {
        settlements = legacySettlements
          .filter((ls) => ls.founded <= yr && (ls.destroyed === null || yr - ls.destroyed <= 60))
          .map((ls) => ({
            id: ls.id,
            name: ls.name,
            x: ls.x,
            y: ls.y,
            population: ls.destroyed !== null && yr >= ls.destroyed ? 0 : ls.population,
            house: ls.house,
            ruler: ls.ruler,
            tech: ls.tech,
            biome: ls.biome,
            danger: ls.danger,
            shielded: false,
            status: ls.destroyed !== null && yr >= ls.destroyed ? 'destroyed' : 'active',
          }));
      }
      const bonded = Number(r.dragonbond_houses ?? 0);
      const isMig = Number(r.migration_year ?? 0) === 1;
      const inferredDragonPop = bonded > 0 ? 28 : isMig ? 92 : 48 + (yr % 60);
      return {
        year: yr,
        totalPopulation: Number(r.total_population),
        activeSettlements: Number(r.active_settlements),
        avgTechLevel: Number(r.avg_tech_level),
        dragonbondHouses: bonded,
        dragonPopulation: hasDragonCol ? Number(r.dragon_population) : inferredDragonPop,
        weaveStability: hasOverlayCols ? Number(r.weave_stability ?? 100) : 100,
        spellplagueActive: hasOverlayCols ? Number(r.spellplague_active ?? 0) === 1 : false,
        migrationYear: isMig,
        activeParties: hasOverlayCols ? parseJsonSafe<ActivePartyFrame[]>(r.active_parties_json, []) : [],
        activeQuests: hasOverlayCols ? parseJsonSafe<ActiveQuestFrame[]>(r.active_quests_json, []) : [],
        activeTradeRoutes: hasOverlayCols
          ? parseJsonSafe<ActiveTradeRouteFrame[]>(r.active_trade_routes_json, [])
          : [],
        activeJourneys: parseJsonSafe<ActiveJourneyFrame[]>(r.active_journeys_json, []),
        factionRelations: parseJsonSafe<FactionRelationFrame[]>(r.faction_relations_json, []),
        livingDungeons: hasOverlayCols
          ? parseJsonSafe<LivingDungeonFrame[]>(r.living_dungeons_json, [])
          : [],
        activeMigrations: hasOverlayCols
          ? parseJsonSafe<ActiveMigrationFrame[]>(r.active_migrations_json, [])
          : [],
        settlements: settlements ?? [],
      };
    });

    // 5. Events (including Historical Causality columns)
    const evCols = new Set(
      queryObjects(db, 'PRAGMA table_info(events)').map((r) => String(r.name)),
    );
    const hasCausalityCols =
      evCols.has('cause_event_id') && evCols.has('root_event_id') && evCols.has('cause_relation');
    const rawEvents = queryObjects(
      db,
      `SELECT id, year, event_type, impact_score, actor_ids_json, settlement_id, summary
              ${hasCausalityCols ? ', cause_event_id, root_event_id, cause_relation' : ''}
       FROM events ORDER BY year ASC, id ASC`,
    );
    const events: HistoryEvent[] = rawEvents.map((r) => {
      const rawType = String(r.event_type);
      const summary = String(r.summary);
      return {
        id: Number(r.id),
        year: Number(r.year),
        eventType: rawType,
        category: mapRawEventTypeToCategory(rawType),
        impactScore: Number(r.impact_score),
        actorIds: parseJsonSafe<number[]>(r.actor_ids_json, []),
        settlementId: r.settlement_id !== null ? Number(r.settlement_id) : null,
        houseHint: extractHouseHint(summary),
        summary,
        causeEventId:
          hasCausalityCols && r.cause_event_id !== null && r.cause_event_id !== undefined
            ? Number(r.cause_event_id)
            : null,
        rootEventId:
          hasCausalityCols && r.root_event_id !== null && r.root_event_id !== undefined
            ? Number(r.root_event_id)
            : null,
        causeRelation:
          hasCausalityCols && r.cause_relation !== null && r.cause_relation !== undefined
            ? String(r.cause_relation)
            : null,
      };
    });

    const maxYear = Number(
      metaMap.get('years_simulated') ??
        snapshots[snapshots.length - 1]?.year ??
        events[events.length - 1]?.year ??
        1,
    );

    // 6. Extended World Metadata Tables (100% parity with export_web_json)
    const rifts: RiftSite[] = tables.has('abyssal_rifts')
      ? queryObjects(
          db,
          'SELECT id, x, y, opened_year, closed_year FROM abyssal_rifts ORDER BY id ASC',
        ).map((r) => ({
          id: Number(r.id),
          x: Number(r.x),
          y: Number(r.y),
          openedYear: Number(r.opened_year),
          closedYear: r.closed_year !== null ? Number(r.closed_year) : null,
        }))
      : [];

    const deadMagicZones: DeadMagicZoneSite[] = tables.has('dead_magic_zones')
      ? queryObjects(
          db,
          'SELECT id, x, y, radius, created_year, expires_year, origin_name FROM dead_magic_zones ORDER BY id ASC',
        ).map((r) => ({
          id: Number(r.id),
          x: Number(r.x),
          y: Number(r.y),
          radius: Number(r.radius),
          createdYear: Number(r.created_year),
          expiresYear: Number(r.expires_year),
          originName: String(r.origin_name),
        }))
      : [];

    const artifacts: ArtifactBiography[] = tables.has('artifacts')
      ? queryObjects(
          db,
          `SELECT id, name, archetype, is_cursed, origin_year, creator_name, creator_race,
                  origin_deed, status, bonus_summary, times_looted, times_buried,
                  times_rediscovered, longest_burial_years, history_json
           FROM artifacts ORDER BY id ASC`,
        ).map((r) => ({
          id: Number(r.id),
          name: String(r.name),
          archetype: String(r.archetype),
          isCursed: Number(r.is_cursed) === 1,
          originYear: Number(r.origin_year),
          creatorName: String(r.creator_name),
          creatorRace: String(r.creator_race),
          originDeed: String(r.origin_deed),
          status: String(r.status),
          bonusSummary: String(r.bonus_summary),
          timesLooted: Number(r.times_looted),
          timesBuried: Number(r.times_buried),
          timesRediscovered: Number(r.times_rediscovered),
          longestBurialYears: Number(r.longest_burial_years),
          history: parseJsonSafe(r.history_json, []),
        }))
      : [];

    const pantheon: DeitySummary[] = tables.has('pantheon')
      ? queryObjects(
          db,
          `SELECT id, name, epithet, domain, alignment, orthodox_sect,
                  worshiper_count, worshiper_share, divine_rank,
                  schism_sects_json, fallen_year, ascended_from
           FROM pantheon`,
        ).map((r) => ({
          id: String(r.id),
          name: String(r.name),
          epithet: String(r.epithet),
          domain: String(r.domain),
          alignment: String(r.alignment),
          orthodoxSect: String(r.orthodox_sect),
          worshiperCount: Number(r.worshiper_count),
          worshiperShare: Number(r.worshiper_share),
          divineRank: String(r.divine_rank),
          schismSects: parseJsonSafe<string[]>(r.schism_sects_json, []),
          fallenYear: r.fallen_year !== null ? Number(r.fallen_year) : null,
          ascendedFrom: r.ascended_from !== null ? String(r.ascended_from) : null,
        }))
      : [];

    const leyLines: LeyLineData[] = tables.has('ley_lines')
      ? queryObjects(db, 'SELECT id, name, points_json, power FROM ley_lines ORDER BY id ASC').map((r) => ({
          id: Number(r.id),
          name: String(r.name),
          points: parseJsonSafe<[number, number][]>(r.points_json, []),
          power: Number(r.power),
        }))
      : [];

    const leyNexuses: LeyNexusData[] = Array.isArray(metaMap.get('ley_nexuses'))
      ? (metaMap.get('ley_nexuses') as LeyNexusData[])
      : [];

    const wildMagicZones: WildMagicZoneSite[] = tables.has('wild_magic_zones')
      ? queryObjects(
          db,
          `SELECT id, x, y, radius, created_year, expires_year, origin_name, surges_count
           FROM wild_magic_zones ORDER BY id ASC`,
        ).map((r) => ({
          id: Number(r.id),
          x: Number(r.x),
          y: Number(r.y),
          radius: Number(r.radius),
          createdYear: Number(r.created_year),
          expiresYear: Number(r.expires_year),
          originName: String(r.origin_name),
          surgesCount: Number(r.surges_count),
        }))
      : [];

    const arcaneOrders: ArcaneOrderSummary[] = tables.has('arcane_orders')
      ? queryObjects(
          db,
          'SELECT id, name, school, founded_year, active FROM arcane_orders',
        ).map((r) => ({
          id: String(r.id),
          name: String(r.name),
          school: String(r.school),
          foundedYear: Number(r.founded_year),
          active: Number(r.active) === 1,
        }))
      : [];

    let guilds: GuildProfile[] = [];
    if (tables.has('guilds')) {
      const rawGuilds = queryObjects(
        db,
        `SELECT id, guild_type, name, founding_year, leader_name, members_count,
                reputation, resources, territory_settlement_ids_json,
                allied_guild_ids_json, rival_guild_ids_json, historical_records_json, active
         FROM guilds ORDER BY id ASC`,
      );
      const guildNameById = new Map<number, string>();
      for (const r of rawGuilds) {
        guildNameById.set(Number(r.id), String(r.name));
      }
      guilds = rawGuilds.map((r) => {
        const terr = parseJsonSafe<number[]>(r.territory_settlement_ids_json, []);
        const alliedIds = parseJsonSafe<number[]>(r.allied_guild_ids_json, []);
        const rivalIds = parseJsonSafe<number[]>(r.rival_guild_ids_json, []);
        return {
          id: Number(r.id),
          guildType: String(r.guild_type),
          name: String(r.name),
          foundingYear: Number(r.founding_year),
          leaderName: String(r.leader_name),
          membersCount: Number(r.members_count),
          reputation: Number(r.reputation),
          resources: Number(r.resources),
          territoryCount: terr.length,
          alliedNames: alliedIds
            .map((aid) => guildNameById.get(aid))
            .filter((n): n is string => Boolean(n)),
          rivalNames: rivalIds
            .map((rid) => guildNameById.get(rid))
            .filter((n): n is string => Boolean(n)),
          historicalRecords: parseJsonSafe(r.historical_records_json, []),
          active: Number(r.active) === 1,
        };
      });
    }

    const notables: NotableInfo[] = tables.has('notables')
      ? queryObjects(db, 'SELECT payload_json FROM notables ORDER BY renown DESC')
          .map((r) => parseJsonSafe<NotableInfo | null>(r.payload_json, null))
          .filter((n): n is NotableInfo => n !== null)
      : [];

    const factions: FactionInfo[] | undefined = tables.has('factions')
      ? queryObjects(
          db,
          `SELECT id, name, tier, government_type, race, subrace_id, ruling_house, capital_settlement_id,
                  ruler_id, ideology, founded_year, collapsed_year, alive
           FROM factions ORDER BY id`,
        ).map((r) => ({
          id: Number(r.id),
          name: String(r.name),
          tier: String(r.tier),
          governmentType: String(r.government_type),
          race: String(r.race),
          subraceId: String(r.subrace_id),
          rulingHouse: String(r.ruling_house),
          capitalSettlementId: Number(r.capital_settlement_id),
          rulerId: r.ruler_id !== null ? Number(r.ruler_id) : null,
          ideology: String(r.ideology),
          foundedYear: Number(r.founded_year),
          collapsedYear: r.collapsed_year !== null ? Number(r.collapsed_year) : null,
          alive: Number(r.alive) === 1,
        }))
      : undefined;

    const wars: WarInfo[] | undefined = tables.has('wars')
      ? queryObjects(
          db,
          `SELECT id, attacker_faction_id, defender_faction_id, attacker_allies_json, defender_allies_json,
                  start_year, end_year, casualties, casus_belli, active, outcome
           FROM wars ORDER BY start_year, id`,
        ).map((r) => ({
          id: Number(r.id),
          attackerFactionId: Number(r.attacker_faction_id),
          defenderFactionId: Number(r.defender_faction_id),
          attackerAllies: parseJsonSafe<number[]>(r.attacker_allies_json, []),
          defenderAllies: parseJsonSafe<number[]>(r.defender_allies_json, []),
          startYear: Number(r.start_year),
          endYear: r.end_year !== null ? Number(r.end_year) : null,
          outcome: r.outcome !== null ? String(r.outcome) : null,
          casusBelli: String(r.casus_belli),
          casualties: Number(r.casualties),
          active: Number(r.active) === 1,
        }))
      : undefined;

    const languages: LanguageInfo[] | undefined = tables.has('languages')
      ? queryObjects(
          db,
          `SELECT id, name, family_name, parent_language_id, secondary_parent_id, founded_year,
                  extinct_year, evolution_stage, evolution_generation, is_creole
           FROM languages ORDER BY id`,
        ).map((r) => ({
          id: String(r.id),
          name: String(r.name),
          familyName: String(r.family_name),
          parentLanguageId: r.parent_language_id !== null ? String(r.parent_language_id) : null,
          secondaryParentId: r.secondary_parent_id !== null ? String(r.secondary_parent_id) : null,
          foundedYear: Number(r.founded_year),
          extinctYear: r.extinct_year !== null ? Number(r.extinct_year) : null,
          evolutionStage: String(r.evolution_stage),
          evolutionGeneration: Number(r.evolution_generation),
          isCreole: Number(r.is_creole) === 1,
        }))
      : undefined;

    const nobleHouses: NobleHouseSummary[] = tables.has('noble_houses')
      ? queryObjects(
          db,
          `SELECT name, race, founded_year, extinct_year, prestige,
                  married_houses_json, rival_houses_json, marriages_count,
                  assassinations_plotted, claims_pressed
           FROM noble_houses
           ORDER BY prestige DESC, marriages_count DESC
           LIMIT 200`,
        ).map((r) => ({
          name: String(r.name),
          race: String(r.race),
          foundedYear: Number(r.founded_year),
          extinctYear: r.extinct_year !== null ? Number(r.extinct_year) : null,
          prestige: Number(r.prestige),
          marriedHouses: parseJsonSafe<string[]>(r.married_houses_json, []),
          rivalHouses: parseJsonSafe<string[]>(r.rival_houses_json, []),
          marriagesCount: Number(r.marriages_count),
          assassinationsPlotted: Number(r.assassinations_plotted),
          claimsPressed: Number(r.claims_pressed),
        }))
      : [];

    const ancientCivilizations: AncientCivilizationSummary[] = tables.has('ancient_civilizations')
      ? queryObjects(
          db,
          `SELECT id, name, archetype, race_label, rise_year, fall_year, fall_cause,
                  ruin_name, artifact_name, language_name, secret_id, secret_name,
                  secret_effect, decipher_progress, language_deciphered,
                  deciphered_year, deciphered_by_name, secret_unlocked,
                  secret_unlocked_year, backfires_count
           FROM ancient_civilizations`,
        ).map((r) => ({
          id: String(r.id),
          name: String(r.name),
          archetype: String(r.archetype),
          raceLabel: String(r.race_label),
          riseYear: Number(r.rise_year),
          fallYear: Number(r.fall_year),
          fallCause: String(r.fall_cause),
          ruinName: String(r.ruin_name),
          artifactName: r.artifact_name !== null ? String(r.artifact_name) : null,
          languageName: String(r.language_name),
          secretId: String(r.secret_id),
          secretName: String(r.secret_name),
          secretEffect: String(r.secret_effect),
          decipherProgress: Number(r.decipher_progress),
          languageDeciphered: Number(r.language_deciphered) === 1,
          decipheredYear: r.deciphered_year !== null ? Number(r.deciphered_year) : null,
          decipheredByName: r.deciphered_by_name !== null ? String(r.deciphered_by_name) : null,
          secretUnlocked: Number(r.secret_unlocked) === 1,
          secretUnlockedYear: r.secret_unlocked_year !== null ? Number(r.secret_unlocked_year) : null,
          backfiresCount: Number(r.backfires_count),
        }))
      : [];

    const cultures: CultureProfile[] = tables.has('cultures')
      ? queryObjects(
          db,
          `SELECT id, name, ethos, native_language, language_family, origin_race,
                  founded_year, extinct_year, parent_culture_ids_json, social_values_json,
                  legal_system, architecture_style, marriage_custom, funeral_tradition,
                  cultural_traditions_json, is_hybrid, shifts_count
           FROM cultures`,
        ).map((r) => ({
          id: String(r.id),
          name: String(r.name),
          ethos: String(r.ethos),
          nativeLanguage: String(r.native_language),
          languageFamily: String(r.language_family),
          originRace: String(r.origin_race),
          foundedYear: Number(r.founded_year),
          extinctYear: r.extinct_year !== null ? Number(r.extinct_year) : null,
          parentCultureIds: parseJsonSafe<string[]>(r.parent_culture_ids_json, []),
          socialValues: parseJsonSafe<string[]>(r.social_values_json, []),
          legalSystem: String(r.legal_system),
          architectureStyle: String(r.architecture_style),
          marriageCustom: String(r.marriage_custom),
          funeralTradition: String(r.funeral_tradition),
          culturalTraditions: parseJsonSafe<string[]>(r.cultural_traditions_json, []),
          isHybrid: Number(r.is_hybrid) === 1,
          shiftsCount: Number(r.shifts_count),
        }))
      : [];

    const ages: HistoricalAge[] = Array.isArray(metaMap.get('dynamic_ages'))
      ? (metaMap.get('dynamic_ages') as HistoricalAge[])
      : [];

    const biomeGrid = (metaMap.get('biome_grid') as BiomeGridData | null | undefined) ?? null;
    const mapWidth = Number(metaMap.get('map_width') ?? biomeGrid?.width ?? DEFAULT_MAP_SIZE);
    const mapHeight = Number(metaMap.get('map_height') ?? biomeGrid?.height ?? DEFAULT_MAP_SIZE);

    return finalizeDataset({
      metadata: {
        width: mapWidth,
        height: mapHeight,
        seed: Number(metaMap.get('seed') ?? 0),
        years: maxYear,
        outcome: String(metaMap.get('outcome') ?? 'SURVIVED'),
        dangerCorridorX: Number(metaMap.get('danger_corridor_x') ?? mapWidth * CORRIDOR_FRACTION),
        sourceLabel: `${filename} (SQLite)`,
        everBondedHouses: Array.isArray(metaMap.get('ever_bonded_houses'))
          ? (metaMap.get('ever_bonded_houses') as string[])
          : [],
        biomeGrid,
        rifts,
        deadMagicZones,
        artifacts,
        pantheon,
        leyLines,
        leyNexuses,
        wildMagicZones,
        arcaneOrders,
        guilds,
        notables,
        factions,
        wars,
        languages,
        nobleHouses,
        ancientCivilizations,
        cultures,
        ages,
      },
      regions,
      snapshots,
      events,
    });
  } finally {
    db.close();
  }
}
