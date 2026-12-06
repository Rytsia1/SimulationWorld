import { getInterpolatedSnapshot } from './timelineIndex';
import {
  extractHouseHint,
  mapRawEventTypeToCategory,
  type HistoryEvent,
  type SettlementFrame,
  type SnapshotFrame,
} from './types';

export type WorldUpdateKind = 'snapshot' | 'delta';

export interface WireEventPayload {
  id: number;
  year: number;
  event_type: string;
  impact_score: number;
  actor_ids: number[];
  settlement_id: number | null;
  summary: string;
  causeEventId?: number | null;
  rootEventId?: number | null;
  causeRelation?: string | null;
}

export interface WorldDeltaPayload {
  baseSeq: number;
  worldChanges: Partial<Omit<SnapshotFrame, 'year' | 'settlements'>>;
  settlementPatches: Array<Partial<SettlementFrame> & { id: number }>;
  settlementRemoved: number[];
}

export interface WorldUpdateMessage {
  seq: number;
  year: number;
  kind: WorldUpdateKind;
  extinct: boolean;
  events: WireEventPayload[];
  snapshot: SnapshotFrame | null;
  delta: WorldDeltaPayload | null;
}

export interface IngestResult {
  status: 'applied' | 'duplicate' | 'gap' | 'resynced';
  seq: number;
  year: number;
  expectedSeq: number;
  needsResync: boolean;
}

export interface BufferRetentionConfig {
  maxFrames: number;
  maxEvents: number;
  importantEventMinImpact: number;
}

export interface BufferStats {
  lastSeq: number;
  simulationYear: number;
  bufferedFrames: number;
  bufferedEvents: number;
  needsResync: boolean;
  extinct: boolean;
  oldestYear: number | null;
  newestYear: number | null;
}

interface BufferedFrameEntry {
  seq: number;
  isKeyframe: boolean;
  frame: SnapshotFrame;
}

const DEFAULT_RETENTION: BufferRetentionConfig = {
  maxFrames: 500,
  /** 0 (or Infinity) = unlimited, lossless retention of 100% of events from Year 1. */
  maxEvents: 0,
  importantEventMinImpact: 7,
};

function cloneSnapshotFrame(frame: SnapshotFrame): SnapshotFrame {
  return {
    ...frame,
    activeParties: frame.activeParties ? [...frame.activeParties] : undefined,
    activeQuests: frame.activeQuests ? [...frame.activeQuests] : undefined,
    activeTradeRoutes: frame.activeTradeRoutes ? [...frame.activeTradeRoutes] : undefined,
    activeJourneys: frame.activeJourneys ? [...frame.activeJourneys] : undefined,
    factionRelations: frame.factionRelations ? [...frame.factionRelations] : undefined,
    livingDungeons: frame.livingDungeons ? [...frame.livingDungeons] : undefined,
    activeMigrations: frame.activeMigrations ? [...frame.activeMigrations] : undefined,
    settlements: frame.settlements.map((s) => ({ ...s })),
  };
}

function normalizeWireEvent(
  raw: WireEventPayload,
  settlementCoords: Map<number, { x: number; y: number }>,
): HistoryEvent {
  const coords =
    raw.settlement_id !== null ? settlementCoords.get(raw.settlement_id) : undefined;
  return {
    id: raw.id,
    year: raw.year,
    eventType: raw.event_type,
    category: mapRawEventTypeToCategory(raw.event_type),
    impactScore: raw.impact_score,
    actorIds: raw.actor_ids ? [...raw.actor_ids] : [],
    settlementId: raw.settlement_id,
    houseHint: extractHouseHint(raw.summary),
    summary: raw.summary,
    x: coords?.x,
    y: coords?.y,
    causeEventId: raw.causeEventId ?? null,
    rootEventId: raw.rootEventId ?? null,
    causeRelation: raw.causeRelation ?? null,
  };
}

/**
 * Bounded, sequence-aware frontend buffer for live WorldUpdate messages.
 *
 * - Deduplicates updates with ``seq <= lastSeq``.
 * - Detects sequence gaps (``seq > lastSeq + 1``) and flags ``needsResync`` until healed
 *   by a full ``snapshot`` keyframe.
 * - Reconstructs 1-year ``SnapshotFrame``s from compact ``WorldDeltaPayload``s so
 *   ``getInterpolatedSnapshot()`` renders smooth animation at any playback speed (1x..20x).
 * - Clamps ``displayYear <= simulationYear`` and never extrapolates fictional future years.
 * - Enforces anchor-safe bounded memory retention while prioritizing high-impact events.
 */
export class WorldUpdateBuffer {
  private readonly retention: BufferRetentionConfig;
  private entries: BufferedFrameEntry[] = [];
  private events: HistoryEvent[] = [];
  private seenEventIds = new Set<number>();
  private lastSeq = 0;
  private simulationYear = 0;
  private needsResync = false;
  private extinct = false;

  constructor(retention?: Partial<BufferRetentionConfig>) {
    const rawMaxEvents = retention?.maxEvents ?? DEFAULT_RETENTION.maxEvents;
    this.retention = {
      maxFrames: Math.max(2, retention?.maxFrames ?? DEFAULT_RETENTION.maxFrames),
      maxEvents: rawMaxEvents <= 0 || !Number.isFinite(rawMaxEvents) ? 0 : Math.max(10, rawMaxEvents),
      importantEventMinImpact:
        retention?.importantEventMinImpact ?? DEFAULT_RETENTION.importantEventMinImpact,
    };
  }

  getStats(): BufferStats {
    const oldest = this.entries.length > 0 ? this.entries[0].frame.year : null;
    const newest =
      this.entries.length > 0 ? this.entries[this.entries.length - 1].frame.year : null;
    return {
      lastSeq: this.lastSeq,
      simulationYear: this.simulationYear,
      bufferedFrames: this.entries.length,
      bufferedEvents: this.events.length,
      needsResync: this.needsResync,
      extinct: this.extinct,
      oldestYear: oldest,
      newestYear: newest,
    };
  }

  getSimulationYear(): number {
    return this.simulationYear;
  }

  getLastSeq(): number {
    return this.lastSeq;
  }

  requiresResync(): boolean {
    return this.needsResync;
  }

  getSnapshots(): SnapshotFrame[] {
    return this.entries.map((e) => e.frame);
  }

  getEvents(): HistoryEvent[] {
    return this.events;
  }

  /**
   * Return the interpolated SnapshotFrame at ``displayYear``, strictly clamped to
   * ``simulationYear`` so the frontend never fabricates future world state.
   */
  getFrameAt(displayYear: number): SnapshotFrame {
    const clampedYear =
      this.simulationYear > 0 ? Math.min(displayYear, this.simulationYear) : displayYear;
    return getInterpolatedSnapshot(this.getSnapshots(), clampedYear);
  }

  getEventsUpTo(displayYear: number): HistoryEvent[] {
    const clampedYear =
      this.simulationYear > 0 ? Math.min(displayYear, this.simulationYear) : displayYear;
    return this.events.filter((e) => e.year <= clampedYear);
  }

  clear(): void {
    this.entries = [];
    this.events = [];
    this.seenEventIds.clear();
    this.lastSeq = 0;
    this.simulationYear = 0;
    this.needsResync = false;
    this.extinct = false;
  }

  /**
   * Ingest a single WorldUpdateMessage, applying sequence checks, delta reconstruction,
   * and optional anchor-safe pruning.
   */
  ingest(update: WorldUpdateMessage, displayYear?: number): IngestResult {
    const expectedSeq = this.lastSeq + 1;

    // 1. Deduplication: ignore already-processed or stale sequence IDs
    if (update.seq <= this.lastSeq) {
      return {
        status: 'duplicate',
        seq: update.seq,
        year: update.year,
        expectedSeq,
        needsResync: this.needsResync,
      };
    }

    const isGap = this.lastSeq > 0 && update.seq > expectedSeq;

    // 2. Gap handling: a delta cannot bridge a sequence gap; a full snapshot heals it
    if (isGap && update.kind !== 'snapshot') {
      this.needsResync = true;
      return {
        status: 'gap',
        seq: update.seq,
        year: update.year,
        expectedSeq,
        needsResync: true,
      };
    }

    // 3. Reconstruct SnapshotFrame
    let nextFrame: SnapshotFrame;
    let resynced = false;

    if (update.kind === 'snapshot') {
      if (!update.snapshot) {
        this.needsResync = true;
        return {
          status: 'gap',
          seq: update.seq,
          year: update.year,
          expectedSeq,
          needsResync: true,
        };
      }
      nextFrame = cloneSnapshotFrame(update.snapshot);
      if (isGap || this.needsResync) {
        resynced = true;
        this.needsResync = false;
      }
    } else {
      const prevEntry = this.entries.length > 0 ? this.entries[this.entries.length - 1] : null;
      if (!prevEntry || !update.delta) {
        this.needsResync = true;
        return {
          status: 'gap',
          seq: update.seq,
          year: update.year,
          expectedSeq,
          needsResync: true,
        };
      }
      nextFrame = this.applyDelta(prevEntry.frame, update.year, update.delta);
    }

    // 4. Append frame & events
    this.entries.push({
      seq: update.seq,
      isKeyframe: update.kind === 'snapshot',
      frame: nextFrame,
    });
    this.lastSeq = update.seq;
    this.simulationYear = Math.max(this.simulationYear, update.year);
    this.extinct = this.extinct || update.extinct;

    const coordsById = new Map<number, { x: number; y: number }>();
    for (const s of nextFrame.settlements) {
      coordsById.set(s.id, { x: s.x, y: s.y });
    }
    for (const rawEv of update.events) {
      if (!this.seenEventIds.has(rawEv.id)) {
        this.seenEventIds.add(rawEv.id);
        this.events.push(normalizeWireEvent(rawEv, coordsById));
      }
    }

    // 5. Enforce bounded retention
    this.prune(displayYear ?? this.simulationYear);

    return {
      status: resynced ? 'resynced' : 'applied',
      seq: update.seq,
      year: update.year,
      expectedSeq,
      needsResync: this.needsResync,
    };
  }

  ingestBatch(updates: readonly WorldUpdateMessage[], displayYear?: number): IngestResult[] {
    return updates.map((u) => this.ingest(u, displayYear));
  }

  /**
   * Merge authoritative historical keyframes & complete event log from the backend
   * (used on attach, restore, or resync recovery so ZERO chronicles or early eras are ever lost).
   */
  hydrateHistory(snapshots: readonly SnapshotFrame[], events: readonly WireEventPayload[]): void {
    const byYear = new Map<number, BufferedFrameEntry>();
    for (const entry of this.entries) {
      byYear.set(entry.frame.year, entry);
    }
    for (const snap of snapshots) {
      const existing = byYear.get(snap.year);
      if (existing) {
        existing.isKeyframe = true;
      } else {
        byYear.set(snap.year, {
          seq: 0,
          isKeyframe: true,
          frame: cloneSnapshotFrame(snap),
        });
      }
      if (snap.year > this.simulationYear) {
        this.simulationYear = snap.year;
      }
    }
    this.entries = Array.from(byYear.values()).sort((a, b) => a.frame.year - b.frame.year);

    const coordsById = new Map<number, { x: number; y: number }>();
    for (const entry of this.entries) {
      for (const s of entry.frame.settlements) {
        coordsById.set(s.id, { x: s.x, y: s.y });
      }
    }

    let added = false;
    for (const rawEv of events) {
      if (!this.seenEventIds.has(rawEv.id)) {
        this.seenEventIds.add(rawEv.id);
        this.events.push(normalizeWireEvent(rawEv, coordsById));
        if (rawEv.year > this.simulationYear) {
          this.simulationYear = rawEv.year;
        }
        added = true;
      }
    }
    if (added) {
      this.events.sort((a, b) => a.year - b.year || a.id - b.id);
    }
  }

  /**
   * Keyframe-preserving retention pruning:
   * - ALWAYS retains every keyframe (Year 1, every 10-year snapshot, migrations, extinction)
   *   so scrubbing back to Year 1 never loses terrain or settlement history.
   * - Retains full 1-year delta frames for the most recent ``maxFrames`` years (and near ``displayYear``),
   *   thinning only older intermediate non-keyframe frames.
   * - When ``maxEvents === 0``, NEVER evicts any event (100% lossless Chronicle from Year 1).
   */
  prune(displayYear: number): void {
    const maxFrames = this.retention.maxFrames;
    if (this.entries.length > maxFrames) {
      const latestYear = this.entries[this.entries.length - 1].frame.year;
      const recentCutoff = latestYear - maxFrames;
      const kept: BufferedFrameEntry[] = [];
      for (const entry of this.entries) {
        const y = entry.frame.year;
        if (
          entry.isKeyframe ||
          y >= recentCutoff ||
          Math.abs(y - displayYear) <= 25
        ) {
          kept.push(entry);
        }
      }
      this.entries = kept;
    }

    const maxEvents = this.retention.maxEvents;
    if (maxEvents > 0 && this.events.length > maxEvents) {
      let toDrop = this.events.length - maxEvents;
      const minImpact = this.retention.importantEventMinImpact;

      // Pass 1: drop oldest low-impact events first
      const kept: HistoryEvent[] = [];
      for (const ev of this.events) {
        if (toDrop > 0 && ev.impactScore < minImpact) {
          this.seenEventIds.delete(ev.id);
          toDrop--;
        } else {
          kept.push(ev);
        }
      }

      // Pass 2: if still over budget, trim oldest remaining events
      if (kept.length > maxEvents) {
        const extra = kept.length - maxEvents;
        for (let i = 0; i < extra; i++) {
          this.seenEventIds.delete(kept[i].id);
        }
        this.events = kept.slice(extra);
      } else {
        this.events = kept;
      }
    }
  }

  private applyDelta(
    prev: SnapshotFrame,
    year: number,
    delta: WorldDeltaPayload,
  ): SnapshotFrame {
    const next: SnapshotFrame = {
      ...cloneSnapshotFrame(prev),
      ...delta.worldChanges,
      year,
    };

    const removed = new Set<number>(delta.settlementRemoved);
    const byId = new Map<number, SettlementFrame>();
    const order: number[] = [];

    for (const s of next.settlements) {
      if (!removed.has(s.id)) {
        byId.set(s.id, s);
        order.push(s.id);
      }
    }

    for (const patch of delta.settlementPatches) {
      const existing = byId.get(patch.id);
      if (existing) {
        byId.set(patch.id, { ...existing, ...patch });
      } else {
        byId.set(patch.id, { ...(patch as SettlementFrame) });
        order.push(patch.id);
      }
    }

    next.settlements = order.map((id) => byId.get(id)!);
    return next;
  }
}
