import initSqlJs, { type SqlJsStatic } from 'sql.js';
import { finalizeDataset } from './timelineIndex';
import {
  extractHouseHint,
  mapRawEventTypeToCategory,
  type BiomeGridData,
  type HistoryEvent,
  type RegionSite,
  type RiftSite,
  type SettlementFrame,
  type SimulationDataset,
  type SnapshotFrame,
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

/**
 * Loads a SimWorld SQLite (.db) file directly in the browser via sql.js WebAssembly.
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

    // 1. Metadata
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

    // 3. Per-settlement snapshots (new schema) or fallback reconstruction from settlements table
    const byYear = new Map<number, SettlementFrame[]>();
    if (tables.has('settlement_snapshots')) {
      const ssCols = new Set(
        queryObjects(db, 'PRAGMA table_info(settlement_snapshots)').map((r) => String(r.name)),
      );
      const hasGrandCols = ssCols.has('faction_name') && ssCols.has('has_archive');
      const hasRaceCols = ssCols.has('race') && ssCols.has('subrace_id');
      const sRows = queryObjects(
        db,
        `SELECT year, settlement_id, name, x, y, population, house, ruler_name,
                tech_level, biome, is_danger_zone, dragon_shielded, status
                ${hasGrandCols ? ', faction_name, has_archive, known_techs_count' : ''}
                ${hasRaceCols ? ', race, subrace_id' : ''}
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
        });
      }
    }

    // Check whether snapshots table has dragon_population column
    const snapCols = new Set(
      queryObjects(db, 'PRAGMA table_info(snapshots)').map((r) => String(r.name)),
    );
    const hasDragonCol = snapCols.has('dragon_population');

    const rawSnaps = queryObjects(
      db,
      `SELECT year, total_population, active_settlements, avg_tech_level,
              dragonbond_houses, ${hasDragonCol ? 'dragon_population,' : ''} migration_year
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
        migrationYear: isMig,
        settlements: settlements ?? [],
      };
    });

    // 4. Events
    const rawEvents = queryObjects(
      db,
      'SELECT id, year, event_type, impact_score, actor_ids_json, settlement_id, summary FROM events ORDER BY year ASC, id ASC',
    );
    const events: HistoryEvent[] = rawEvents.map((r) => {
      const rawType = String(r.event_type);
      const summary = String(r.summary);
      let actorIds: number[] = [];
      try {
        actorIds = JSON.parse(String(r.actor_ids_json ?? '[]'));
      } catch {
        actorIds = [];
      }
      return {
        id: Number(r.id),
        year: Number(r.year),
        eventType: rawType,
        category: mapRawEventTypeToCategory(rawType),
        impactScore: Number(r.impact_score),
        actorIds,
        settlementId: r.settlement_id !== null ? Number(r.settlement_id) : null,
        houseHint: extractHouseHint(summary),
        summary,
      };
    });

    const maxYear = Number(
      metaMap.get('years_simulated') ??
        snapshots[snapshots.length - 1]?.year ??
        events[events.length - 1]?.year ??
        1,
    );

    const rifts: RiftSite[] = tables.has('abyssal_rifts')
      ? queryObjects(
          db,
          'SELECT id, x, y, opened_year, closed_year FROM abyssal_rifts ORDER BY opened_year ASC',
        ).map((r) => ({
          id: Number(r.id),
          x: Number(r.x),
          y: Number(r.y),
          openedYear: Number(r.opened_year),
          closedYear: r.closed_year !== null ? Number(r.closed_year) : null,
        }))
      : [];

    const biomeGrid = (metaMap.get('biome_grid') as BiomeGridData | null | undefined) ?? null;
    const mapWidth = Number(metaMap.get('map_width') ?? biomeGrid?.width ?? 100);
    const mapHeight = Number(metaMap.get('map_height') ?? biomeGrid?.height ?? 100);

    return finalizeDataset({
      metadata: {
        width: mapWidth,
        height: mapHeight,
        seed: Number(metaMap.get('seed') ?? 0),
        years: maxYear,
        outcome: String(metaMap.get('outcome') ?? 'SURVIVED'),
        dangerCorridorX: Number(metaMap.get('danger_corridor_x') ?? mapWidth * 0.56),
        sourceLabel: `${filename} (SQLite)`,
        everBondedHouses: Array.isArray(metaMap.get('ever_bonded_houses'))
          ? (metaMap.get('ever_bonded_houses') as string[])
          : [],
        biomeGrid,
        rifts,
      },
      regions,
      snapshots,
      events,
    });
  } finally {
    db.close();
  }
}
