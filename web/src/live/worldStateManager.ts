import type {
  HistoryEvent,
  HouseInfo,
  RegionSite,
  SimulationDataset,
  SnapshotFrame,
  WorldMetadata,
} from '../data/types';
import {
  WorldUpdateBuffer,
  type BufferRetentionConfig,
  type BufferStats,
  type IngestResult,
  type WireEventPayload,
  type WorldUpdateMessage,
} from '../data/updateBuffer';
import type { LiveRuntimeStatus, LiveWorldMetadataPayload } from './wsClient';
import { CORRIDOR_FRACTION, DEFAULT_MAP_SIZE } from '../map/geometry';

/**
 * Incremental live world state manager wrapping ``WorldUpdateBuffer``.
 *
 * Applies incoming ``WorldUpdateMessage`` deltas & keyframes incrementally without
 * reconstructing the full ``SimulationDataset`` from scratch on every yearly tick,
 * and exposes a shallow-cloned ``SimulationDataset`` view compatible with all 5
 * existing visual components (WorldMapCanvas, ChroniclePanel, SettlementInspector,
 * PopulationChart, TimelineScrubber).
 */
export class LiveWorldStateManager {
  private readonly buffer: WorldUpdateBuffer;
  private metadata: WorldMetadata;
  private regions: RegionSite[] = [];
  private housesByName = new Map<string, HouseInfo>();
  private housesArray: HouseInfo[] = [];
  private everBondedSet = new Set<string>();
  private settlementCoords: Record<number, { x: number; y: number; name: string }> = {};
  private majorEvents: HistoryEvent[] = [];
  private majorEventIds = new Set<number>();
  private initialized = false;
  private overview: Partial<WorldMetadata> = {};

  constructor(retention?: Partial<BufferRetentionConfig>) {
    this.buffer = new WorldUpdateBuffer(retention);
    this.metadata = {
      width: DEFAULT_MAP_SIZE,
      height: DEFAULT_MAP_SIZE,
      seed: 42,
      years: 1,
      outcome: 'LIVE',
      dangerCorridorX: DEFAULT_MAP_SIZE * CORRIDOR_FRACTION,
      sourceLabel: 'Live Simulation',
      everBondedHouses: [],
      biomeGrid: null,
    };
  }

  isInitialized(): boolean {
    return this.initialized;
  }

  applyInit(
    sessionId: string,
    rawMeta: LiveWorldMetadataPayload,
    status?: LiveRuntimeStatus,
  ): SimulationDataset {
    this.regions = rawMeta.regions ? [...rawMeta.regions] : [];
    const simYear = Math.max(1, status?.simulation_year ?? this.buffer.getSimulationYear(), 1);
    this.metadata = {
      width: rawMeta.width || DEFAULT_MAP_SIZE,
      height: rawMeta.height || DEFAULT_MAP_SIZE,
      seed: rawMeta.seed,
      years: simYear,
      outcome: status?.extinct ? 'EXTINCTION' : 'LIVE',
      dangerCorridorX: rawMeta.dangerCorridorX ?? (rawMeta.width || DEFAULT_MAP_SIZE) * CORRIDOR_FRACTION,
      sourceLabel: `Live Session ${sessionId} (Seed ${rawMeta.seed})`,
      everBondedHouses: Array.from(this.everBondedSet),
      biomeGrid: rawMeta.biomeGrid ?? null,
      ...this.overview,
    };
    this.initialized = true;
    return this.getDatasetView();
  }

  applyUpdate(update: WorldUpdateMessage, displayYear?: number): IngestResult {
    const prevEventCount = this.buffer.getEvents().length;
    const result = this.buffer.ingest(update, displayYear);

    if (result.status === 'applied' || result.status === 'resynced') {
      const snapshots = this.buffer.getSnapshots();
      const latestFrame = snapshots.length > 0 ? snapshots[snapshots.length - 1] : null;

      // Incrementally index settlements & houses from the latest frame only (O(settlements))
      if (latestFrame) {
        const houseCounts = new Map<string, number>();
        for (const s of latestFrame.settlements) {
          this.settlementCoords[s.id] = { x: s.x, y: s.y, name: s.name };
          if (s.status === 'active' && s.house && s.house !== 'Unclaimed') {
            houseCounts.set(s.house, (houseCounts.get(s.house) ?? 0) + 1);
            if (s.shielded) {
              this.everBondedSet.add(s.house);
            }
            const existing = this.housesByName.get(s.house);
            if (existing) {
              existing.lastYear = Math.max(existing.lastYear, latestFrame.year);
              existing.dragonbound = existing.dragonbound || s.shielded;
              existing.peakSettlements = Math.max(
                existing.peakSettlements,
                houseCounts.get(s.house) ?? 1,
              );
            } else {
              const info: HouseInfo = {
                name: s.house,
                dragonbound: s.shielded,
                firstYear: latestFrame.year,
                lastYear: latestFrame.year,
                peakSettlements: 1,
                eventCount: 0,
              };
              this.housesByName.set(s.house, info);
              this.housesArray.push(info);
            }
          }
        }
      }

      // Incrementally index newly appended events only (O(new events this tick))
      const allEvents = this.buffer.getEvents();
      const startIdx = Math.max(0, Math.min(prevEventCount, allEvents.length));
      for (let i = startIdx; i < allEvents.length; i++) {
        const ev = allEvents[i];
        if (ev.houseHint) {
          const h = this.housesByName.get(ev.houseHint);
          if (h) {
            h.eventCount += 1;
            h.lastYear = Math.max(h.lastYear, ev.year);
          }
        }
        if (ev.impactScore >= 8 && !this.majorEventIds.has(ev.id)) {
          this.majorEventIds.add(ev.id);
          this.majorEvents.push(ev);
        }
      }

      this.metadata = {
        ...this.metadata,
        years: Math.max(1, this.buffer.getSimulationYear()),
        outcome: update.extinct ? 'EXTINCTION' : this.metadata.outcome,
        everBondedHouses: Array.from(this.everBondedSet),
      };
    }

    return result;
  }

  /** Hydrate full historical keyframes & 100% of events from backend `/history` endpoint. */
  applyHistory(snapshots: readonly SnapshotFrame[], events: readonly WireEventPayload[]): SimulationDataset {
    this.buffer.hydrateHistory(snapshots, events);

    // Rebuild house, coordinate, and major-event indices across complete hydrated history
    this.housesByName.clear();
    this.housesArray = [];
    this.everBondedSet.clear();
    this.majorEvents = [];
    this.majorEventIds.clear();

    for (const frame of this.buffer.getSnapshots()) {
      const houseCounts = new Map<string, number>();
      for (const s of frame.settlements) {
        this.settlementCoords[s.id] = { x: s.x, y: s.y, name: s.name };
        if (s.status === 'active' && s.house && s.house !== 'Unclaimed') {
          houseCounts.set(s.house, (houseCounts.get(s.house) ?? 0) + 1);
          if (s.shielded) this.everBondedSet.add(s.house);
          const existing = this.housesByName.get(s.house);
          if (existing) {
            existing.firstYear = Math.min(existing.firstYear, frame.year);
            existing.lastYear = Math.max(existing.lastYear, frame.year);
            existing.dragonbound = existing.dragonbound || s.shielded;
            existing.peakSettlements = Math.max(existing.peakSettlements, houseCounts.get(s.house) ?? 1);
          } else {
            const info: HouseInfo = {
              name: s.house,
              dragonbound: s.shielded,
              firstYear: frame.year,
              lastYear: frame.year,
              peakSettlements: 1,
              eventCount: 0,
            };
            this.housesByName.set(s.house, info);
            this.housesArray.push(info);
          }
        }
      }
    }

    for (const ev of this.buffer.getEvents()) {
      if (ev.houseHint) {
        const h = this.housesByName.get(ev.houseHint);
        if (h) {
          h.eventCount += 1;
          h.lastYear = Math.max(h.lastYear, ev.year);
        }
      }
      if (ev.impactScore >= 8 && !this.majorEventIds.has(ev.id)) {
        this.majorEventIds.add(ev.id);
        this.majorEvents.push(ev);
      }
    }

    this.metadata = {
      ...this.metadata,
      years: Math.max(1, this.buffer.getSimulationYear()),
      everBondedHouses: Array.from(this.everBondedSet),
    };
    return this.getDatasetView();
  }

  /** Merge the on-demand overview payload (notables, realms, wars, ...) into metadata and return a fresh view. */
  setOverview(o: Partial<WorldMetadata>): SimulationDataset {
    this.overview = { ...this.overview, ...o };
    this.metadata = { ...this.metadata, ...this.overview };
    return this.getDatasetView();
  }

  getDatasetView(): SimulationDataset {
    return {
      metadata: this.metadata,
      regions: this.regions,
      snapshots: this.buffer.getSnapshots(),
      events: this.buffer.getEvents(),
      houses: this.housesArray,
      majorEvents: this.majorEvents,
      ages: this.metadata.ages ?? [],
      settlementCoords: this.settlementCoords,
    };
  }

  getFrameAt(displayYear: number): SnapshotFrame {
    return this.buffer.getFrameAt(displayYear);
  }

  getSimulationYear(): number {
    return this.buffer.getSimulationYear();
  }

  getLastSeq(): number {
    return this.buffer.getLastSeq();
  }

  requiresResync(): boolean {
    return this.buffer.requiresResync();
  }

  getStats(): BufferStats {
    return this.buffer.getStats();
  }

  reset(): void {
    this.buffer.clear();
    this.housesByName.clear();
    this.housesArray = [];
    this.everBondedSet.clear();
    this.settlementCoords = {};
    this.majorEvents = [];
    this.majorEventIds.clear();
    this.initialized = false;
    this.overview = {};
  }
}
