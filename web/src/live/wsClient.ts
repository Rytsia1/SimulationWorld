import type {
  AncientCivilizationSummary,
  AncientSettlementSite,
  ArcaneOrderSummary,
  ArtifactBiography,
  BiomeGridData,
  CelestialHostInfo,
  CultureProfile,
  DeadMagicZoneSite,
  DeitySummary,
  FactionInfo,
  GreatWonderInfo,
  GuildProfile,
  HistoricalAge,
  HistoricalConsequenceInfo,
  HistoricalMemoryInfo,
  HunterOrderInfo,
  InfernalPactInfo,
  InstitutionInfo,
  LanguageInfo,
  LeyLineData,
  LeyNexusData,
  LycanPackInfo,
  MagicalDiscoveryInfo,
  MapLandmarkInfo,
  MercenaryCompanyInfo,
  MultilateralTreatyInfo,
  NobleHouseSummary,
  NotableInfo,
  PirateHavenInfo,
  PlanarLordInfo,
  RegionSite,
  RiftSite,
  SoulContractInfo,
  TerrainScarInfo,
  UrbanDistrictInfo,
  VampireCovenInfo,
  WarInfo,
  WildMagicZoneSite,
  WorldCouncilInfo,
} from '../data/types';
import type { SnapshotFrame } from '../data/types';
import type { WireEventPayload, WorldUpdateMessage } from '../data/updateBuffer';

export const DEFAULT_API_BASE_URL =
  (import.meta as unknown as { env?: Record<string, string | undefined> }).env
    ?.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000';

export interface LiveRuntimeStatus {
  state: 'IDLE' | 'RUNNING' | 'PAUSED' | 'STOPPED' | 'COMPLETED' | string;
  seed: number;
  simulation_year: number;
  ticks_completed: number;
  target_ticks_per_sec: number;
  tick_interval_ms: number;
  actual_ticks_per_sec: number;
  avg_ticks_per_sec: number;
  last_tick_ms: number;
  avg_tick_ms: number;
  overrun_ticks: number;
  cadence_lagging: boolean;
  extinct: boolean;
  total_population: number;
  active_settlements: number;
  buffered_ticks: number;
  latest_seq: number;
  buffered_updates: number;
  uptime_seconds: number;
}

export interface LiveWorldMetadataPayload {
  width: number;
  height: number;
  seed: number;
  years: number;
  dangerCorridorX: number;
  biomeGrid?: BiomeGridData | null;
  regions: RegionSite[];
}

export interface LiveSessionSummary {
  session_id: string;
  worker_pid: number | null;
  subscribers: number;
  status: LiveRuntimeStatus;
  metadata?: LiveWorldMetadataPayload;
}

export interface CreateSimulationParams {
  seed?: number;
  years?: number;
  map_width?: number;
  map_height?: number;
  geography_profile?: string;
  target_ticks_per_sec?: number;
  full_snapshot_interval?: number;
  buffer_size?: number;
  checkpoint_interval?: number;
  max_checkpoints?: number;
  auto_start?: boolean;
}

export type ServerWsMessage =
  | {
      type: 'init';
      session_id: string;
      worker_pid: number | null;
      metadata: LiveWorldMetadataPayload;
      status: LiveRuntimeStatus;
    }
  | {
      type: 'update';
      session_id: string;
      update: WorldUpdateMessage;
      status: LiveRuntimeStatus;
    }
  | {
      type: 'update_batch';
      session_id: string;
      updates: WorldUpdateMessage[];
      status: LiveRuntimeStatus;
    }
  | {
      type: 'status';
      session_id: string;
      status: LiveRuntimeStatus;
    }
  | {
      type: 'resync';
      session_id: string;
      reason: string;
      latest_seq: number;
    }
  | {
      type: 'error';
      session_id?: string;
      code: string;
      message: string;
    };

export type WsConnectionState =
  | 'disconnected'
  | 'connecting'
  | 'connected'
  | 'reconnecting'
  | 'error';

function normalizeBaseUrl(baseUrl: string): string {
  return baseUrl.trim().replace(/\/+$/, '');
}

export function toWebSocketBaseUrl(apiBaseUrl: string): string {
  const norm = normalizeBaseUrl(apiBaseUrl);
  if (norm.startsWith('https://')) return `wss://${norm.slice('https://'.length)}`;
  if (norm.startsWith('http://')) return `ws://${norm.slice('http://'.length)}`;
  return norm;
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export async function createSimulation(
  apiBaseUrl: string,
  params: CreateSimulationParams = {},
): Promise<LiveSessionSummary> {
  return fetchJson<LiveSessionSummary>(`${normalizeBaseUrl(apiBaseUrl)}/simulations`, {
    method: 'POST',
    body: JSON.stringify(params),
  });
}

export async function listSimulations(
  apiBaseUrl: string,
): Promise<{ simulations: LiveSessionSummary[] }> {
  return fetchJson<{ simulations: LiveSessionSummary[] }>(
    `${normalizeBaseUrl(apiBaseUrl)}/simulations`,
  );
}

export async function getSimulation(
  apiBaseUrl: string,
  sessionId: string,
): Promise<LiveSessionSummary> {
  return fetchJson<LiveSessionSummary>(
    `${normalizeBaseUrl(apiBaseUrl)}/simulations/${encodeURIComponent(sessionId)}`,
  );
}

export interface LiveOverviewPayload {
  ages?: HistoricalAge[];
  notables: NotableInfo[];
  factions: FactionInfo[];
  wars: WarInfo[];
  languages: LanguageInfo[];
  nobleHouses: NobleHouseSummary[];
  guilds: GuildProfile[];
  arcaneOrders: ArcaneOrderSummary[];
  cultures: CultureProfile[];
  pantheon: DeitySummary[];
  artifacts?: ArtifactBiography[];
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
  rifts?: RiftSite[];
  deadMagicZones?: DeadMagicZoneSite[];
  leyLines?: LeyLineData[];
  leyNexuses?: LeyNexusData[];
  wildMagicZones?: WildMagicZoneSite[];
}

export interface PersistedSessionStat {
  session_id: string;
  seed: number;
  current_year: number;
  status: string;
  active: boolean;
  updated_at: string;
  checkpoint_count: number;
  checkpoint_bytes: number;
  map_bytes: number;
  history_bytes: number;
  total_bytes: number;
}

export interface StorageStatsResponse {
  db_path: string;
  db_bytes: number;
  wal_bytes: number;
  total_disk_bytes: number;
  session_count: number;
  total_checkpoints: number;
  generated_worlds_count: number;
  generated_worlds_bytes: number;
  sessions: PersistedSessionStat[];
}

export interface VacuumStorageResponse {
  before_bytes: number;
  after_bytes: number;
  reclaimed_bytes: number;
  pruned_sessions: string[];
}

export function getExportSimulationUrl(
  apiBaseUrl: string,
  sessionId: string,
  format: 'json' | 'db',
): string {
  return `${normalizeBaseUrl(apiBaseUrl)}/simulations/${encodeURIComponent(sessionId)}/export?format=${format}`;
}

export async function getStorageStats(apiBaseUrl: string): Promise<StorageStatsResponse> {
  return fetchJson<StorageStatsResponse>(`${normalizeBaseUrl(apiBaseUrl)}/storage/stats`);
}

export async function vacuumStorage(
  apiBaseUrl: string,
  pruneInactive = false,
): Promise<VacuumStorageResponse> {
  return fetchJson<VacuumStorageResponse>(`${normalizeBaseUrl(apiBaseUrl)}/storage/vacuum`, {
    method: 'POST',
    body: JSON.stringify({ prune_inactive: pruneInactive }),
  });
}

export async function deletePersistedSession(
  apiBaseUrl: string,
  sessionId: string,
): Promise<{ session_id: string; deleted: boolean }> {
  return fetchJson(`${normalizeBaseUrl(apiBaseUrl)}/storage/sessions/${encodeURIComponent(sessionId)}`, {
    method: 'DELETE',
  });
}

export async function getOverview(
  apiBaseUrl: string,
  sessionId: string,
): Promise<{ session_id: string; year: number | null; overview: LiveOverviewPayload }> {
  return fetchJson(`${normalizeBaseUrl(apiBaseUrl)}/simulations/${encodeURIComponent(sessionId)}/overview`);
}

export interface LiveHistoryPayload {
  session_id: string;
  simulation_year: number;
  latest_seq: number;
  total_events: number;
  events: WireEventPayload[];
  snapshots: SnapshotFrame[];
}

export async function getSimulationHistory(
  apiBaseUrl: string,
  sessionId: string,
  sinceEventId = 0,
  includeSnapshots = true,
): Promise<LiveHistoryPayload> {
  const qs = `?since_event_id=${encodeURIComponent(String(sinceEventId))}&include_snapshots=${includeSnapshots ? 'true' : 'false'}`;
  return fetchJson<LiveHistoryPayload>(
    `${normalizeBaseUrl(apiBaseUrl)}/simulations/${encodeURIComponent(sessionId)}/history${qs}`,
  );
}

export async function setSimulationCadence(
  apiBaseUrl: string,
  sessionId: string,
  targetTicksPerSec: number,
): Promise<{ session_id: string; target_ticks_per_sec: number; status: LiveRuntimeStatus }> {
  return fetchJson(
    `${normalizeBaseUrl(apiBaseUrl)}/simulations/${encodeURIComponent(sessionId)}/cadence`,
    {
      method: 'POST',
      body: JSON.stringify({ target_ticks_per_sec: targetTicksPerSec }),
    },
  );
}

export async function pauseSimulation(
  apiBaseUrl: string,
  sessionId: string,
): Promise<{ session_id: string; status: LiveRuntimeStatus }> {
  return fetchJson(
    `${normalizeBaseUrl(apiBaseUrl)}/simulations/${encodeURIComponent(sessionId)}/pause`,
    { method: 'POST' },
  );
}

export async function resumeSimulation(
  apiBaseUrl: string,
  sessionId: string,
): Promise<{ session_id: string; status: LiveRuntimeStatus }> {
  return fetchJson(
    `${normalizeBaseUrl(apiBaseUrl)}/simulations/${encodeURIComponent(sessionId)}/resume`,
    { method: 'POST' },
  );
}

export async function stepSimulation(
  apiBaseUrl: string,
  sessionId: string,
): Promise<{ session_id: string; year: number; status: LiveRuntimeStatus }> {
  return fetchJson(
    `${normalizeBaseUrl(apiBaseUrl)}/simulations/${encodeURIComponent(sessionId)}/step`,
    { method: 'POST' },
  );
}

export async function checkpointSimulation(
  apiBaseUrl: string,
  sessionId: string,
): Promise<{ session_id: string; checkpoint: Record<string, unknown>; status: LiveRuntimeStatus }> {
  return fetchJson(
    `${normalizeBaseUrl(apiBaseUrl)}/simulations/${encodeURIComponent(sessionId)}/checkpoint`,
    { method: 'POST' },
  );
}

export async function deleteSimulation(
  apiBaseUrl: string,
  sessionId: string,
): Promise<{ session_id: string; deleted: boolean }> {
  return fetchJson(
    `${normalizeBaseUrl(apiBaseUrl)}/simulations/${encodeURIComponent(sessionId)}`,
    { method: 'DELETE' },
  );
}

export interface WebSocketClientCallbacks {
  getLastSeq: () => number;
  onMessage: (msg: ServerWsMessage) => void;
  onStateChange: (state: WsConnectionState, detail?: string) => void;
}

/**
 * Reconnect-capable WebSocket client for ``WS /ws/simulations/{sessionId}?last_seq=N``.
 * On unexpected disconnect, retries with exponential backoff passing the latest ``last_seq``
 * so the backend streams missed updates or triggers a clean keyframe resync.
 */
export class SimWorldWebSocketClient {
  private readonly apiBaseUrl: string;
  private readonly sessionId: string;
  private readonly callbacks: WebSocketClientCallbacks;
  private ws: WebSocket | null = null;
  private intentionalClose = false;
  private reconnectTimer: number | null = null;
  private attempt = 0;

  constructor(
    apiBaseUrl: string,
    sessionId: string,
    callbacks: WebSocketClientCallbacks,
  ) {
    this.apiBaseUrl = apiBaseUrl;
    this.sessionId = sessionId;
    this.callbacks = callbacks;
  }

  connect(): void {
    this.intentionalClose = false;
    this.clearReconnectTimer();
    this.openSocket(false);
  }

  reconnectNow(): void {
    this.clearReconnectTimer();
    if (this.ws) {
      try {
        this.ws.close(1000, 'resync');
      } catch {
        // ignore
      }
      this.ws = null;
    }
    this.intentionalClose = false;
    this.openSocket(true);
  }

  disconnect(): void {
    this.intentionalClose = true;
    this.clearReconnectTimer();
    if (this.ws) {
      try {
        this.ws.close(1000, 'client_disconnect');
      } catch {
        // ignore
      }
      this.ws = null;
    }
    this.callbacks.onStateChange('disconnected');
  }

  private openSocket(isReconnect: boolean): void {
    const wsBase = toWebSocketBaseUrl(this.apiBaseUrl);
    const lastSeq = Math.max(0, this.callbacks.getLastSeq());
    const url = `${wsBase}/ws/simulations/${encodeURIComponent(this.sessionId)}?last_seq=${lastSeq}`;

    this.callbacks.onStateChange(isReconnect ? 'reconnecting' : 'connecting');

    const ws = new WebSocket(url);
    this.ws = ws;

    ws.onopen = () => {
      if (this.ws !== ws) return;
      this.attempt = 0;
      this.callbacks.onStateChange('connected');
    };

    ws.onmessage = (ev) => {
      if (this.ws !== ws) return;
      try {
        const msg = JSON.parse(String(ev.data)) as ServerWsMessage;
        this.callbacks.onMessage(msg);
      } catch (err) {
        this.callbacks.onStateChange('error', `Invalid WS payload: ${String(err)}`);
      }
    };

    ws.onerror = () => {
      if (this.ws !== ws || this.intentionalClose) return;
      this.callbacks.onStateChange('reconnecting', 'WebSocket transport error');
    };

    ws.onclose = (ev) => {
      if (this.ws !== ws) return;
      this.ws = null;

      // Do not auto-reconnect if explicitly closed or if backend reported session deleted/not found
      if (this.intentionalClose || ev.code === 4404 || ev.code === 1001) {
        this.callbacks.onStateChange('disconnected');
        return;
      }

      const delayMs = Math.min(5000, 500 * Math.pow(2, Math.min(this.attempt, 4)));
      this.attempt += 1;
      this.callbacks.onStateChange(
        'reconnecting',
        `Disconnected (code ${ev.code}); retrying in ${Math.round(delayMs / 100) / 10}s`,
      );
      this.reconnectTimer = window.setTimeout(() => {
        this.reconnectTimer = null;
        if (!this.intentionalClose) {
          this.openSocket(true);
        }
      }, delayMs);
    };
  }

  private clearReconnectTimer(): void {
    if (this.reconnectTimer !== null) {
      window.clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }
}
