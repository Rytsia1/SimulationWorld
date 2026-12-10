import { useState } from 'react';
import type { LiveSimulationHook } from '../hooks/useLiveSimulation';
import type { PlaybackSpeed } from './TimelineScrubber';

export interface NewLiveWorldParams {
  seed: number;
  mapWidth: number;
  mapHeight: number;
  geographyProfile: string;
}

interface LiveControlBarProps {
  live: LiveSimulationHook;
  displayYear: number;
  speed: PlaybackSpeed;
  lagYears: number;
  onStartNewWorld: (params: NewLiveWorldParams) => Promise<void>;
  onFollowLive: () => void;
  onClosePanel: () => void;
}

const SIZE_PRESETS = [
  { id: 'STANDARD', label: '60×60', w: 60, h: 60 },
  { id: 'LARGE', label: '80×80', w: 80, h: 80 },
  { id: 'HUGE', label: '120×120', w: 120, h: 120 },
  { id: 'CONTINENTAL', label: '180×180', w: 180, h: 180 },
  { id: 'COLOSSAL', label: '240×240', w: 240, h: 240 },
  { id: 'CUSTOM', label: 'Custom...', w: 160, h: 160 },
] as const;

const LIVE_PROFILES = [
  { id: 'BALANCED', label: 'Balanced' },
  { id: 'SUPERCONTINENT', label: 'Supercontinent' },
  { id: 'ARCHIPELAGO', label: 'Archipelago' },
  { id: 'HIGHLAND', label: 'Highland' },
  { id: 'VERDANT', label: 'Verdant' },
  { id: 'ARID_VOLCANIC', label: 'Arid/Volcanic' },
] as const;

export function LiveControlBar({
  live,
  displayYear,
  speed,
  lagYears,
  onStartNewWorld,
  onFollowLive,
  onClosePanel,
}: LiveControlBarProps) {
  const [seedInput, setSeedInput] = useState<string>('42');
  const [sizePreset, setSizePreset] = useState<string>('STANDARD');
  const [customW, setCustomW] = useState<string>('240');
  const [customH, setCustomH] = useState<string>('180');
  const [profile, setProfile] = useState<string>('BALANCED');
  const [attachInput, setAttachInput] = useState<string>('');
  const [storageOpen, setStorageOpen] = useState<boolean>(false);

  const clampDim = (raw: string, fallback: number) =>
    Math.max(48, Math.min(240, Number.parseInt(raw, 10) || fallback));

  const resolvedDims = () => {
    if (sizePreset === 'CUSTOM') {
      return { w: clampDim(customW, 160), h: clampDim(customH, 160) };
    }
    const found = SIZE_PRESETS.find((p) => p.id === sizePreset);
    return found ? { w: found.w, h: found.h } : { w: 60, h: 60 };
  };

  const fmtMb = (bytes: number) => `${(bytes / (1024 * 1024)).toFixed(2)} MB`;

  const backendState = live.runtimeStatus?.state ?? 'OFFLINE';
  const totalSavedEvents = live.liveDataset?.events.length ?? 0;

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
      {/* Left: Live Session Lifecycle & Persistence Controls */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="inline-flex items-center gap-1.5 font-semibold uppercase tracking-wide">
          <span
            className="h-2 w-2 rounded-full"
            style={{ backgroundColor: connDotColor }}
          />
          <span>Live Session</span>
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
              title="World map dimensions (up to 240x240 tiles)"
            >
              Map
              <select
                value={sizePreset}
                onChange={(e) => setSizePreset(e.target.value)}
                className="h-7 rounded border px-1.5 text-xs tabular-nums"
                style={{
                  backgroundColor: 'var(--bg-panel)',
                  borderColor: 'var(--border-subtle)',
                  color: 'var(--text-primary)',
                }}
              >
                {SIZE_PRESETS.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                  </option>
                ))}
              </select>
            </label>
            {sizePreset === 'CUSTOM' && (
              <div className="inline-flex items-center gap-1 text-[11px]" style={{ color: 'var(--text-secondary)' }}>
                <input
                  type="number"
                  min={48}
                  max={240}
                  value={customW}
                  onChange={(e) => setCustomW(e.target.value)}
                  aria-label="Custom map width (48 to 240)"
                  className="h-7 w-14 rounded border px-1.5 text-xs tabular-nums"
                  style={{
                    backgroundColor: 'var(--bg-panel)',
                    borderColor: 'var(--border-subtle)',
                    color: 'var(--text-primary)',
                  }}
                />
                <span>×</span>
                <input
                  type="number"
                  min={48}
                  max={240}
                  value={customH}
                  onChange={(e) => setCustomH(e.target.value)}
                  aria-label="Custom map height (48 to 240)"
                  className="h-7 w-14 rounded border px-1.5 text-xs tabular-nums"
                  style={{
                    backgroundColor: 'var(--bg-panel)',
                    borderColor: 'var(--border-subtle)',
                    color: 'var(--text-primary)',
                  }}
                />
              </div>
            )}
            <label
              className="inline-flex items-center gap-1 text-[11px]"
              style={{ color: 'var(--text-secondary)' }}
            >
              Land
              <select
                value={profile}
                onChange={(e) => setProfile(e.target.value)}
                className="h-7 rounded border px-1.5 text-xs"
                style={{
                  backgroundColor: 'var(--bg-panel)',
                  borderColor: 'var(--border-subtle)',
                  color: 'var(--text-primary)',
                }}
              >
                {LIVE_PROFILES.map((pr) => (
                  <option key={pr.id} value={pr.id}>
                    {pr.label}
                  </option>
                ))}
              </select>
            </label>
            <button
              type="button"
              disabled={live.busy}
              onClick={() => {
                const { w, h } = resolvedDims();
                void onStartNewWorld({
                  seed: Number(seedInput) || 42,
                  mapWidth: w,
                  mapHeight: h,
                  geographyProfile: profile,
                });
              }}
              className="h-7 rounded px-2.5 font-semibold transition-opacity disabled:opacity-50"
              style={{
                backgroundColor: 'var(--accent-gold)',
                color: '#120e07',
              }}
            >
              {live.busy ? 'Generating...' : 'New Live World'}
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

            <button
              type="button"
              disabled={live.busy}
              onClick={() => void live.checkpointBackend()}
              className="h-7 rounded border px-2 font-medium disabled:opacity-40"
              style={{ borderColor: 'var(--border-subtle)', color: 'var(--text-primary)' }}
              title="Save incremental SQLite checkpoint (requires backend started with SIMWORLD_DB_PATH)"
            >
              Checkpoint
            </button>

            <a
              href={live.getExportUrl('json') ?? '#'}
              download
              className="inline-flex h-7 items-center rounded border px-2 font-medium"
              style={{ borderColor: 'var(--border-subtle)', color: 'var(--text-primary)' }}
              title="Download this live simulation as a web-ready JSON bundle"
            >
              Export JSON
            </a>

            <a
              href={live.getExportUrl('db') ?? '#'}
              download
              className="inline-flex h-7 items-center rounded border px-2 font-medium"
              style={{ borderColor: 'var(--border-subtle)', color: 'var(--text-primary)' }}
              title="Download this live simulation as a portable SQLite .db file"
            >
              Export .db
            </a>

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

        <div className="relative">
          <button
            type="button"
            onClick={() => {
              const next = !storageOpen;
              setStorageOpen(next);
              if (next) void live.refreshStorageStats();
            }}
            className="h-7 rounded border px-2 font-medium"
            style={{
              borderColor: storageOpen ? 'var(--accent-gold)' : 'var(--border-subtle)',
              color: storageOpen ? 'var(--accent-gold)' : 'var(--text-secondary)',
            }}
            title="Inspect live_sessions.db size, manage saved sessions, and compact SQLite"
          >
            Storage{live.storageStats ? ` (${fmtMb(live.storageStats.total_disk_bytes)})` : ''}
          </button>

          {storageOpen && (
            <div
              className="absolute left-0 top-full z-40 mt-1.5 w-96 max-w-[90vw] rounded-lg border p-3 shadow-xl"
              style={{
                backgroundColor: 'var(--bg-panel)',
                borderColor: 'var(--border-strong)',
                color: 'var(--text-primary)',
              }}
            >
              <div className="flex items-center justify-between gap-2 border-b pb-2" style={{ borderColor: 'var(--border-subtle)' }}>
                <div>
                  <div className="font-atlas text-[11px] font-bold tracking-wider" style={{ color: 'var(--accent-gold)' }}>
                    LIVE STORAGE &amp; SESSIONS
                  </div>
                  {live.storageStats && (
                    <div className="text-[10px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
                      Disk: {fmtMb(live.storageStats.total_disk_bytes)} · {live.storageStats.session_count} sessions · {live.storageStats.total_checkpoints} checkpoints
                    </div>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => void live.refreshStorageStats()}
                  className="rounded border px-1.5 py-0.5 text-[10px]"
                  style={{ borderColor: 'var(--border-subtle)', color: 'var(--text-secondary)' }}
                >
                  Refresh
                </button>
              </div>

              <div className="mt-2 flex flex-wrap gap-1.5">
                <button
                  type="button"
                  disabled={live.busy}
                  onClick={() => void live.compactStorage(false)}
                  className="rounded border px-2 py-1 text-[10px] font-semibold disabled:opacity-40"
                  style={{ borderColor: 'var(--border-subtle)', color: 'var(--text-primary)' }}
                >
                  Compact DB (VACUUM)
                </button>
                <button
                  type="button"
                  disabled={live.busy}
                  onClick={() => void live.compactStorage(true)}
                  className="rounded border px-2 py-1 text-[10px] font-semibold disabled:opacity-40"
                  style={{ borderColor: 'var(--accent-crimson)', color: 'var(--accent-crimson)' }}
                >
                  Prune Inactive + VACUUM
                </button>
              </div>

              <div className="atlas-scroll mt-2.5 max-h-52 space-y-1.5 overflow-y-auto">
                {!live.storageStats && (
                  <p className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                    Loading storage telemetry...
                  </p>
                )}
                {live.storageStats && live.storageStats.sessions.length === 0 && (
                  <p className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                    No persisted sessions yet.
                  </p>
                )}
                {live.storageStats?.sessions.map((s) => (
                  <div
                    key={s.session_id}
                    className="flex items-center justify-between gap-2 rounded border p-2 text-[11px]"
                    style={{
                      backgroundColor: 'var(--bg-elevated)',
                      borderColor: s.session_id === live.sessionId ? 'var(--accent-gold)' : 'var(--border-subtle)',
                    }}
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5 font-mono text-[11px] font-semibold">
                        <span className="truncate">{s.session_id}</span>
                        <span
                          className="rounded px-1 text-[9px] uppercase"
                          style={{
                            backgroundColor: s.active ? 'rgba(34,197,94,0.16)' : 'rgba(148,163,184,0.16)',
                            color: s.active ? '#22c55e' : 'var(--text-muted)',
                          }}
                        >
                          {s.active ? 'active' : s.status.toLowerCase()}
                        </span>
                      </div>
                      <div className="text-[10px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
                        Seed {s.seed} · Yr {s.current_year.toLocaleString()} · {s.checkpoint_count} ckpts · {fmtMb(s.total_bytes)}
                      </div>
                    </div>
                    <div className="flex shrink-0 items-center gap-1">
                      {!s.active && (
                        <button
                          type="button"
                          onClick={() => {
                            live.attachSession(s.session_id);
                            setStorageOpen(false);
                          }}
                          className="rounded border px-1.5 py-0.5 text-[10px]"
                          style={{ borderColor: 'var(--border-subtle)', color: 'var(--accent-gold)' }}
                        >
                          Attach
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={live.busy}
                        onClick={() => void live.removePersistedSession(s.session_id)}
                        className="rounded border px-1.5 py-0.5 text-[10px] disabled:opacity-40"
                        style={{ borderColor: 'var(--accent-crimson)', color: 'var(--accent-crimson)' }}
                      >
                        Delete
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Right: Synced Session Telemetry */}
      <div
        className="flex flex-wrap items-center gap-3 text-[11px]"
        style={{ color: 'var(--text-secondary)' }}
      >
        {live.sessionId && (
          <>
            <span className="tabular-nums">
              Year:{' '}
              <strong style={{ color: 'var(--accent-gold)' }}>
                Y{Math.round(displayYear).toLocaleString()}
              </strong>
              {lagYears >= 1.5 && (
                <span style={{ color: 'var(--text-muted)' }}>
                  {' '}/ Y{live.simulationYear.toLocaleString()}
                </span>
              )}
            </span>
            <span className="tabular-nums">
              Synced:{' '}
              <strong style={{ color: 'var(--text-primary)' }}>{speed}×</strong>
            </span>
            <span className="tabular-nums" title="100% of historical events from Year 1 are preserved">
              Chronicles:{' '}
              <strong style={{ color: 'var(--accent-teal)' }}>
                {totalSavedEvents.toLocaleString()}
              </strong>{' '}
              saved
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
                Return to Live (-{Math.round(lagYears)}y)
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
