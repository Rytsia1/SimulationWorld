import { useState } from 'react';
import type { LiveSimulationHook } from '../hooks/useLiveSimulation';
import {
  BUFFER_STATUS_META,
  type BufferPlaybackStatus,
  type ThroughputComparison,
} from '../live/animationState';

interface LiveControlBarProps {
  live: LiveSimulationHook;
  displayYear: number;
  bufferStatus: BufferPlaybackStatus;
  throughput: ThroughputComparison;
  lagYears: number;
  onStartNewWorld: (seed: number, targetTicksPerSec: number) => Promise<void>;
  onFollowLive: () => void;
  onClosePanel: () => void;
}

const CADENCE_PRESETS = [5, 10, 20] as const;

export function LiveControlBar({
  live,
  displayYear,
  bufferStatus,
  throughput,
  lagYears,
  onStartNewWorld,
  onFollowLive,
  onClosePanel,
}: LiveControlBarProps) {
  const [seedInput, setSeedInput] = useState<string>('42');
  const [cadenceTps, setCadenceTps] = useState<number>(20);
  const [attachInput, setAttachInput] = useState<string>('');

  const backendState = live.runtimeStatus?.state ?? 'OFFLINE';
  const isRunning = backendState === 'RUNNING';
  const isPausedOrIdle = backendState === 'PAUSED' || backendState === 'IDLE';
  const statusMeta = BUFFER_STATUS_META[bufferStatus];

  const connDotColor =
    live.connectionState === 'connected'
      ? '#22c55e'
      : live.connectionState === 'reconnecting' || live.connectionState === 'connecting'
        ? '#f59e0b'
        : '#94a3b8';

  return (
    <div
      className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-2 text-xs"
      style={{
        backgroundColor: 'var(--bg-ground)',
        borderColor: 'var(--border-subtle)',
      }}
      role="region"
      aria-label="Backend simulation engine controls"
    >
      {/* Left: Backend Simulation Engine Controls (strictly separated from Animation Play/Pause) */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="inline-flex items-center gap-1.5 font-semibold uppercase tracking-wide">
          <span
            className="h-2 w-2 rounded-full"
            style={{ backgroundColor: connDotColor }}
          />
          <span>Simulation Engine</span>
        </span>

        {!live.sessionId ? (
          <>
            <input
              type="text"
              value={live.apiBaseUrl}
              onChange={(e) => live.setApiBaseUrl(e.target.value)}
              aria-label="Backend API URL"
              className="h-7 w-44 rounded border px-2 text-xs"
              style={{
                backgroundColor: 'var(--bg-panel)',
                borderColor: 'var(--border-subtle)',
                color: 'var(--text-primary)',
              }}
              placeholder="http://127.0.0.1:8000"
            />
            <label
              className="inline-flex items-center gap-1 text-[11px]"
              style={{ color: 'var(--text-secondary)' }}
            >
              Seed
              <input
                type="number"
                value={seedInput}
                onChange={(e) => setSeedInput(e.target.value)}
                className="h-7 w-16 rounded border px-1.5 text-xs tabular-nums"
                style={{
                  backgroundColor: 'var(--bg-panel)',
                  borderColor: 'var(--border-subtle)',
                  color: 'var(--text-primary)',
                }}
              />
            </label>
            <label
              className="inline-flex items-center gap-1 text-[11px]"
              style={{ color: 'var(--text-secondary)' }}
              title="Fixed backend simulation cadence (ticks/sec), independent of frontend animation speed"
            >
              Cadence
              <select
                value={cadenceTps}
                onChange={(e) => setCadenceTps(Number(e.target.value))}
                className="h-7 rounded border px-1.5 text-xs tabular-nums"
                style={{
                  backgroundColor: 'var(--bg-panel)',
                  borderColor: 'var(--border-subtle)',
                  color: 'var(--text-primary)',
                }}
              >
                {CADENCE_PRESETS.map((tps) => (
                  <option key={tps} value={tps}>
                    {tps} tps
                  </option>
                ))}
              </select>
            </label>
            <button
              type="button"
              disabled={live.busy}
              onClick={() => void onStartNewWorld(Number(seedInput) || 42, cadenceTps)}
              className="h-7 rounded px-2.5 font-semibold transition-opacity disabled:opacity-50"
              style={{
                backgroundColor: 'var(--accent-gold)',
                color: '#120e07',
              }}
            >
              {live.busy ? 'Starting...' : 'New Live World'}
            </button>
            <div className="inline-flex items-center gap-1">
              <input
                type="text"
                value={attachInput}
                onChange={(e) => setAttachInput(e.target.value)}
                placeholder="Session ID..."
                aria-label="Attach to existing session ID"
                className="h-7 w-28 rounded border px-2 text-xs"
                style={{
                  backgroundColor: 'var(--bg-panel)',
                  borderColor: 'var(--border-subtle)',
                  color: 'var(--text-primary)',
                }}
              />
              <button
                type="button"
                disabled={!attachInput.trim() || live.busy}
                onClick={() => live.attachSession(attachInput)}
                className="h-7 rounded border px-2 font-medium disabled:opacity-40"
                style={{ borderColor: 'var(--border-subtle)', color: 'var(--text-primary)' }}
              >
                Attach
              </button>
            </div>
          </>
        ) : (
          <>
            <span
              className="rounded border px-2 py-0.5 font-mono text-[11px]"
              style={{ borderColor: 'var(--border-subtle)', color: 'var(--text-secondary)' }}
            >
              #{live.sessionId} · {backendState}
            </span>

            {isRunning ? (
              <button
                type="button"
                disabled={live.busy}
                onClick={() => void live.pauseBackend()}
                className="h-7 rounded border px-2.5 font-semibold"
                style={{ borderColor: 'var(--border-strong)', color: 'var(--text-primary)' }}
                title="Stop the backend engine from generating new years"
              >
                Pause Simulation
              </button>
            ) : (
              <button
                type="button"
                disabled={live.busy}
                onClick={() => void live.resumeBackend()}
                className="h-7 rounded px-2.5 font-semibold"
                style={{ backgroundColor: 'var(--accent-teal)', color: '#0b1416' }}
                title="Resume backend engine yearly tick generation"
              >
                Resume Simulation
              </button>
            )}

            <button
              type="button"
              disabled={live.busy || !isPausedOrIdle}
              onClick={() => void live.stepBackend()}
              className="h-7 rounded border px-2.5 font-medium disabled:opacity-40"
              style={{ borderColor: 'var(--border-subtle)', color: 'var(--text-primary)' }}
              title="Advance backend engine by exactly 1 year manually (requires paused simulation)"
            >
              Step Year
            </button>

            <button
              type="button"
              disabled={live.busy}
              onClick={() => void live.checkpointBackend()}
              className="h-7 rounded border px-2 font-medium disabled:opacity-40"
              style={{ borderColor: 'var(--border-subtle)', color: 'var(--text-primary)' }}
              title="Save SQLite checkpoint (requires backend started with SIMWORLD_DB_PATH)"
            >
              Checkpoint
            </button>

            <button
              type="button"
              onClick={() => void live.stopAndDeleteSession()}
              className="h-7 rounded border px-2 font-medium"
              style={{ borderColor: 'var(--accent-crimson)', color: 'var(--accent-crimson)' }}
            >
              Stop Session
            </button>
          </>
        )}
      </div>

      {/* Right: Independent Engine Throughput vs. Animation Speed Telemetry (7.5 & 7.6) */}
      <div
        className="flex flex-wrap items-center gap-3 text-[11px]"
        style={{ color: 'var(--text-secondary)' }}
      >
        {live.sessionId && (
          <>
            <span className="tabular-nums">
              Display:{' '}
              <strong style={{ color: 'var(--text-primary)' }}>
                Y{Math.round(displayYear).toLocaleString()}
              </strong>
            </span>
            <span className="tabular-nums">
              Sim:{' '}
              <strong style={{ color: 'var(--accent-gold)' }}>
                Y{live.simulationYear.toLocaleString()}
              </strong>
            </span>
            <span
              className="inline-flex items-center gap-1 rounded border px-2 py-0.5 tabular-nums"
              style={{
                borderColor: throughput.isThroughputLimited
                  ? '#f59e0b'
                  : 'var(--border-subtle)',
                color: throughput.isThroughputLimited ? '#f59e0b' : 'var(--text-primary)',
              }}
              title={
                throughput.isThroughputLimited
                  ? 'Animation speed exceeds backend engine throughput; playback catches up to live edge and waits for new backend ticks.'
                  : 'Independent backend engine throughput vs. frontend animation playback rate'
              }
            >
              <span>
                Engine {throughput.engineActualTps.toFixed(1)}/{throughput.engineTargetTps} y/s
              </span>
              <span style={{ color: 'var(--text-secondary)' }}>·</span>
              <span>
                Anim {throughput.selectedAnimationSpeed}× ({throughput.effectiveDisplayRate.toFixed(1)} y/s)
              </span>
              {throughput.isThroughputLimited && (
                <strong className="ml-1 uppercase text-[10px]">Throughput-Limited</strong>
              )}
            </span>

            <span
              className="hidden items-center gap-1 md:inline-flex"
              title={statusMeta.description}
            >
              <span
                className="h-1.5 w-1.5 rounded-full"
                style={{ backgroundColor: statusMeta.dotColor }}
              />
              <span>{statusMeta.label}</span>
            </span>

            {lagYears >= 1.5 && (
              <button
                type="button"
                onClick={onFollowLive}
                className="h-6 rounded px-2 text-[11px] font-semibold"
                style={{
                  backgroundColor: 'var(--accent-gold-bg)',
                  color: 'var(--accent-gold)',
                }}
              >
                Follow Live (-{Math.round(lagYears)}y)
              </button>
            )}
          </>
        )}

        {live.lastCheckpointMessage && (
          <span style={{ color: 'var(--accent-teal)' }}>{live.lastCheckpointMessage}</span>
        )}
        {live.errorMessage && (
          <span style={{ color: 'var(--accent-crimson)' }} role="alert">
            {live.errorMessage}
          </span>
        )}

        <button
          type="button"
          onClick={onClosePanel}
          className="h-6 rounded border px-2 text-[11px]"
          style={{ borderColor: 'var(--border-subtle)', color: 'var(--text-secondary)' }}
        >
          Hide
        </button>
      </div>
    </div>
  );
}
