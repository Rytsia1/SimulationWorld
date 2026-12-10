import { useCallback, useEffect, useRef, useState } from 'react';
import type { SimulationDataset } from '../data/types';
import { LiveWorldStateManager } from '../live/worldStateManager';
import {
  checkpointSimulation,
  createSimulation,
  DEFAULT_API_BASE_URL,
  deletePersistedSession,
  deleteSimulation,
  getExportSimulationUrl,
  getOverview,
  getSimulationHistory,
  getStorageStats,
  pauseSimulation,
  resumeSimulation,
  setSimulationCadence,
  SimWorldWebSocketClient,
  stepSimulation,
  vacuumStorage,
  type LiveRuntimeStatus,
  type ServerWsMessage,
  type StorageStatsResponse,
  type WsConnectionState,
} from '../live/wsClient';

export interface StartLiveSessionOptions {
  seed?: number;
  years?: number;
  mapWidth?: number;
  mapHeight?: number;
  geographyProfile?: string;
  targetTicksPerSec?: number;
  autoStart?: boolean;
}

export interface LiveSimulationHook {
  apiBaseUrl: string;
  setApiBaseUrl: (url: string) => void;
  sessionId: string | null;
  connectionState: WsConnectionState;
  connectionDetail: string | null;
  runtimeStatus: LiveRuntimeStatus | null;
  simulationYear: number;
  lastSeq: number;
  needsResync: boolean;
  liveDataset: SimulationDataset | null;
  busy: boolean;
  errorMessage: string | null;
  lastCheckpointMessage: string | null;
  setDisplayYearHint: (year: number) => void;
  startNewSession: (opts?: StartLiveSessionOptions) => Promise<boolean>;
  attachSession: (sessionId: string) => void;
  pauseBackend: () => Promise<void>;
  resumeBackend: () => Promise<void>;
  stepBackend: () => Promise<number | null>;
  setBackendSpeed: (ticksPerSec: number) => Promise<void>;
  backfillHistory: (includeSnapshots?: boolean) => Promise<void>;
  checkpointBackend: () => Promise<void>;
  disconnectOnly: () => void;
  stopAndDeleteSession: () => Promise<void>;
  /** Fetch notables/realms/wars/ages/institutions/etc. from the backend; resolves to the year it covers (null on failure). */
  refreshOverview: () => Promise<number | null>;
  storageStats: StorageStatsResponse | null;
  refreshStorageStats: () => Promise<void>;
  compactStorage: (pruneInactive?: boolean) => Promise<void>;
  removePersistedSession: (sid: string) => Promise<void>;
  getExportUrl: (format: 'json' | 'db') => string | null;
}

/**
 * Live simulation hook (6.2) managing REST session control, reconnect-capable WebSocket
 * streaming, incremental ``LiveWorldStateManager`` updates, and live status telemetry.
 */
export function useLiveSimulation(): LiveSimulationHook {
  const [apiBaseUrl, setApiBaseUrl] = useState<string>(DEFAULT_API_BASE_URL);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [connectionState, setConnectionState] = useState<WsConnectionState>('disconnected');
  const [connectionDetail, setConnectionDetail] = useState<string | null>(null);
  const [runtimeStatus, setRuntimeStatus] = useState<LiveRuntimeStatus | null>(null);
  const [simulationYear, setSimulationYear] = useState<number>(0);
  const [lastSeq, setLastSeq] = useState<number>(0);
  const [needsResync, setNeedsResync] = useState<boolean>(false);
  const [liveDataset, setLiveDataset] = useState<SimulationDataset | null>(null);
  const [busy, setBusy] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [lastCheckpointMessage, setLastCheckpointMessage] = useState<string | null>(null);
  const [storageStats, setStorageStats] = useState<StorageStatsResponse | null>(null);

  const stateManagerRef = useRef<LiveWorldStateManager>(
    new LiveWorldStateManager({ maxFrames: 500, maxEvents: 0, importantEventMinImpact: 7 }),
  );
  const wsClientRef = useRef<SimWorldWebSocketClient | null>(null);
  const displayYearRef = useRef<number>(1);
  const apiBaseUrlRef = useRef<string>(apiBaseUrl);
  apiBaseUrlRef.current = apiBaseUrl;
  const backfillInFlightRef = useRef<boolean>(false);

  const runHistoryBackfill = useCallback(async (sid: string, baseUrl: string, includeSnapshots = true) => {
    if (backfillInFlightRef.current) return;
    backfillInFlightRef.current = true;
    try {
      const payload = await getSimulationHistory(baseUrl, sid, 0, includeSnapshots);
      const view = stateManagerRef.current.applyHistory(payload.snapshots, payload.events);
      setSimulationYear((prev) => Math.max(prev, payload.simulation_year || 0));
      setLiveDataset(view);
    } catch {
      // Non-fatal: keep live stream running
    } finally {
      backfillInFlightRef.current = false;
    }
  }, []);

  const setDisplayYearHint = useCallback((year: number) => {
    displayYearRef.current = year;
  }, []);

  const closeCurrentSocket = useCallback(() => {
    if (wsClientRef.current) {
      wsClientRef.current.disconnect();
      wsClientRef.current = null;
    }
  }, []);

  const openSessionSocket = useCallback(
    (targetSessionId: string, baseUrl: string) => {
      closeCurrentSocket();
      const client = new SimWorldWebSocketClient(baseUrl, targetSessionId, {
        getLastSeq: () => stateManagerRef.current.getLastSeq(),
        onStateChange: (state, detail) => {
          setConnectionState(state);
          setConnectionDetail(detail ?? null);
        },
        onMessage: (msg: ServerWsMessage) => {
          const mgr = stateManagerRef.current;
          if (msg.type === 'init') {
            const view = mgr.applyInit(msg.session_id, msg.metadata, msg.status);
            setRuntimeStatus(msg.status);
            const initYear = Math.max(mgr.getSimulationYear(), msg.status.simulation_year || 0);
            setSimulationYear(initYear);
            setLiveDataset(view);
            setErrorMessage(null);
            // Backfill complete history from Year 1 whenever attaching to an existing/restored session
            if (initYear > 1) {
              void runHistoryBackfill(msg.session_id, baseUrl, true);
            }
            return;
          }

          if (msg.type === 'status') {
            setRuntimeStatus(msg.status);
            setSimulationYear((prev) => Math.max(prev, msg.status.simulation_year || 0));
            return;
          }

          if (msg.type === 'resync') {
            setNeedsResync(true);
            // Recover any missed intermediate chronicles & keyframes from authoritative backend history
            void runHistoryBackfill(targetSessionId, baseUrl, true);
            return;
          }

          if (msg.type === 'error') {
            setErrorMessage(`${msg.code}: ${msg.message}`);
            return;
          }

          if (msg.type === 'update' || msg.type === 'update_batch') {
            const incoming = msg.type === 'update_batch' ? msg.updates : [msg.update];
            let anyApplied = false;
            let hitGap = false;
            for (const u of incoming) {
              const ingestRes = mgr.applyUpdate(u, displayYearRef.current);
              if (ingestRes.status === 'gap') {
                hitGap = true;
                break;
              }
              if (ingestRes.status === 'applied' || ingestRes.status === 'resynced') {
                anyApplied = true;
              }
            }

            setRuntimeStatus(msg.status);
            setLastSeq(mgr.getLastSeq());
            setSimulationYear(mgr.getSimulationYear());
            setNeedsResync(mgr.requiresResync());

            if (hitGap) {
              // Trigger immediate reconnect so server sends missed updates or keyframe resync
              client.reconnectNow();
              return;
            }
            if (anyApplied) {
              // Single React state update per WebSocket batch (8.3)
              setLiveDataset(mgr.getDatasetView());
            }
          }
        },
      });
      wsClientRef.current = client;
      client.connect();
    },
    [closeCurrentSocket],
  );

  const startNewSession = useCallback(
    async (opts?: StartLiveSessionOptions): Promise<boolean> => {
      setBusy(true);
      setErrorMessage(null);
      setLastCheckpointMessage(null);
      try {
        const base = apiBaseUrlRef.current;
        const summary = await createSimulation(base, {
          seed: opts?.seed ?? 42,
          years: opts?.years ?? 10_000,
          map_width: opts?.mapWidth ?? 60,
          map_height: opts?.mapHeight ?? 60,
          geography_profile: opts?.geographyProfile ?? 'BALANCED',
          target_ticks_per_sec: opts?.targetTicksPerSec ?? 20.0,
          full_snapshot_interval: 10,
          buffer_size: 512,
          auto_start: opts?.autoStart ?? true,
        });

        stateManagerRef.current.reset();
        if (summary.metadata) {
          const initialView = stateManagerRef.current.applyInit(
            summary.session_id,
            summary.metadata,
            summary.status,
          );
          setLiveDataset(initialView);
        }
        setSessionId(summary.session_id);
        setRuntimeStatus(summary.status);
        setSimulationYear(summary.status.simulation_year || 1);
        setLastSeq(0);
        setNeedsResync(false);
        openSessionSocket(summary.session_id, base);
        return true;
      } catch (err) {
        setErrorMessage(err instanceof Error ? err.message : String(err));
        return false;
      } finally {
        setBusy(false);
      }
    },
    [openSessionSocket],
  );

  const attachSession = useCallback(
    (targetSessionId: string) => {
      const trimmed = targetSessionId.trim();
      if (!trimmed) return;
      setErrorMessage(null);
      setLastCheckpointMessage(null);
      stateManagerRef.current.reset();
      setSessionId(trimmed);
      setLastSeq(0);
      setSimulationYear(0);
      setNeedsResync(false);
      openSessionSocket(trimmed, apiBaseUrlRef.current);
    },
    [openSessionSocket],
  );

  const pauseBackend = useCallback(async () => {
    if (!sessionId) return;
    setErrorMessage(null);
    try {
      const res = await pauseSimulation(apiBaseUrlRef.current, sessionId);
      setRuntimeStatus(res.status);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    }
  }, [sessionId]);

  const resumeBackend = useCallback(async () => {
    if (!sessionId) return;
    setErrorMessage(null);
    try {
      const res = await resumeSimulation(apiBaseUrlRef.current, sessionId);
      setRuntimeStatus(res.status);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    }
  }, [sessionId]);

  const setBackendSpeed = useCallback(
    async (ticksPerSec: number) => {
      if (!sessionId) return;
      try {
        const res = await setSimulationCadence(apiBaseUrlRef.current, sessionId, ticksPerSec);
        setRuntimeStatus(res.status);
      } catch (err) {
        setErrorMessage(err instanceof Error ? err.message : String(err));
      }
    },
    [sessionId],
  );

  const backfillHistory = useCallback(
    async (includeSnapshots = true) => {
      if (!sessionId) return;
      await runHistoryBackfill(sessionId, apiBaseUrlRef.current, includeSnapshots);
    },
    [sessionId, runHistoryBackfill],
  );

  const stepBackend = useCallback(async (): Promise<number | null> => {
    if (!sessionId) return null;
    setBusy(true);
    setErrorMessage(null);
    try {
      const res = await stepSimulation(apiBaseUrlRef.current, sessionId);
      setRuntimeStatus(res.status);
      return typeof res.year === 'number' ? res.year : res.status.simulation_year;
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
      return null;
    } finally {
      setBusy(false);
    }
  }, [sessionId]);

  const checkpointBackend = useCallback(async () => {
    if (!sessionId) return;
    setBusy(true);
    setErrorMessage(null);
    try {
      const res = await checkpointSimulation(apiBaseUrlRef.current, sessionId);
      setRuntimeStatus(res.status);
      const yr = res.checkpoint.year ?? res.status.simulation_year;
      setLastCheckpointMessage(`Saved checkpoint at Year ${String(yr)}`);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }, [sessionId]);

  const overviewInFlightRef = useRef(false);
  const refreshOverview = useCallback(async (): Promise<number | null> => {
    if (!sessionId || overviewInFlightRef.current) return null;
    overviewInFlightRef.current = true;
    try {
      const res = await getOverview(apiBaseUrlRef.current, sessionId);
      setLiveDataset(stateManagerRef.current.setOverview(res.overview));
      return res.year ?? stateManagerRef.current.getSimulationYear();
    } catch {
      return null; // keep last good data
    } finally {
      overviewInFlightRef.current = false;
    }
  }, [sessionId]);

  const disconnectOnly = useCallback(() => {
    closeCurrentSocket();
    setConnectionState('disconnected');
    setConnectionDetail('Disconnected (session still running on backend)');
  }, [closeCurrentSocket]);

  const stopAndDeleteSession = useCallback(async () => {
    closeCurrentSocket();
    const sid = sessionId;
    setSessionId(null);
    setRuntimeStatus(null);
    setLiveDataset(null);
    setSimulationYear(0);
    setLastSeq(0);
    setNeedsResync(false);
    setLastCheckpointMessage(null);
    stateManagerRef.current.reset();
    if (!sid) return;
    try {
      await deleteSimulation(apiBaseUrlRef.current, sid);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    }
  }, [closeCurrentSocket, sessionId]);

  const refreshStorageStats = useCallback(async () => {
    try {
      const stats = await getStorageStats(apiBaseUrlRef.current);
      setStorageStats(stats);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    }
  }, []);

  const compactStorage = useCallback(async (pruneInactive = false) => {
    setBusy(true);
    setErrorMessage(null);
    try {
      const res = await vacuumStorage(apiBaseUrlRef.current, pruneInactive);
      const mb = (res.reclaimed_bytes / (1024 * 1024)).toFixed(2);
      setLastCheckpointMessage(
        `Compacted DB (reclaimed ${mb} MB${res.pruned_sessions.length ? `, pruned ${res.pruned_sessions.length} old` : ''})`,
      );
      const stats = await getStorageStats(apiBaseUrlRef.current);
      setStorageStats(stats);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }, []);

  const removePersistedSession = useCallback(async (sid: string) => {
    setBusy(true);
    setErrorMessage(null);
    try {
      if (sid === sessionId) {
        closeCurrentSocket();
        setSessionId(null);
        setLiveDataset(null);
        setRuntimeStatus(null);
        stateManagerRef.current.reset();
      }
      await deletePersistedSession(apiBaseUrlRef.current, sid);
      const stats = await getStorageStats(apiBaseUrlRef.current);
      setStorageStats(stats);
      setLastCheckpointMessage(`Deleted session ${sid}`);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }, [closeCurrentSocket, sessionId]);

  const getExportUrl = useCallback(
    (format: 'json' | 'db') => {
      if (!sessionId) return null;
      return getExportSimulationUrl(apiBaseUrlRef.current, sessionId, format);
    },
    [sessionId],
  );

  useEffect(() => {
    return () => {
      closeCurrentSocket();
    };
  }, [closeCurrentSocket]);

  return {
    apiBaseUrl,
    setApiBaseUrl,
    sessionId,
    connectionState,
    connectionDetail,
    runtimeStatus,
    simulationYear,
    lastSeq,
    needsResync,
    liveDataset,
    busy,
    errorMessage,
    lastCheckpointMessage,
    setDisplayYearHint,
    startNewSession,
    attachSession,
    pauseBackend,
    resumeBackend,
    stepBackend,
    setBackendSpeed,
    backfillHistory,
    checkpointBackend,
    disconnectOnly,
    stopAndDeleteSession,
    refreshOverview,
    storageStats,
    refreshStorageStats,
    compactStorage,
    removePersistedSession,
    getExportUrl,
  };
}
