import { useEffect, useRef, useState } from 'react';
import { CloseIcon } from './Icons';

interface WorldCreatorModalProps {
  open: boolean;
  apiBaseUrl: string;
  onClose: () => void;
  onWorldStarted: (sessionId: string) => void;
}

interface PreviewSettlement {
  id: number;
  name: string;
  x: number;
  y: number;
  biome: string;
  race: string;
  population: number;
  urbanTier: string;
  specialization: string;
}

interface PreviewCivilization {
  id: number;
  name: string;
  tier: string;
  race: string;
  governmentForm: string;
  primaryEconomy: string;
}

interface PreviewPayload {
  map: {
    width: number;
    height: number;
    biomeGrid: {
      width: number;
      height: number;
      legend: string[];
      cells: string;
    } | null;
    biomeCounts: Record<string, number>;
  };
  settlements: PreviewSettlement[];
  civilizations: PreviewCivilization[];
  geographicalFeatures: {
    rivers: { id: number; name: string; length: number }[];
    lakes: { id: number; name: string; tileCount: number }[];
    deltas: { id: number; name: string }[];
    watersheds: { id: number; name: string }[];
    aquifers: { id: number; name: string }[];
    canonPins: { id: string; name: string; x: number; y: number; biome: string }[];
  };
  summaryCounts: Record<string, number>;
}

interface ValidationIssue {
  category: string;
  severity: string;
  code: string;
  entity_type: string;
  entity_id: string;
  message: string;
}

interface ValidationReport {
  valid: boolean;
  error_count: number;
  warning_count: number;
  category_counts: Record<string, number>;
  issues: ValidationIssue[];
}

const BIOME_COLORS: Record<string, string> = {
  OCEAN: '#12263a',
  COASTAL: '#2f6f8f',
  PLAINS: '#7c9a59',
  FOREST: '#2e5e3a',
  UNDERGROUND: '#5c5470',
  VOLCANIC: '#8c3b2b',
  TUNDRA: '#9fb4c7',
};

const WORLD_SIZES = ['COMPACT', 'STANDARD', 'LARGE', 'HUGE', 'CONTINENTAL', 'COLOSSAL', 'CUSTOM'] as const;
const GEO_PROFILES = ['BALANCED', 'SUPERCONTINENT', 'ARCHIPELAGO', 'HIGHLAND', 'VERDANT', 'ARID_VOLCANIC'] as const;

export function WorldCreatorModal({
  open,
  apiBaseUrl,
  onClose,
  onWorldStarted,
}: WorldCreatorModalProps) {
  const [name, setName] = useState<string>('');
  const [worldSeed, setWorldSeed] = useState<number>(42);
  const [worldSize, setWorldSize] = useState<(typeof WORLD_SIZES)[number]>('STANDARD');
  const [customWidth, setCustomWidth] = useState<number>(200);
  const [customHeight, setCustomHeight] = useState<number>(160);
  const [geoProfile, setGeoProfile] = useState<(typeof GEO_PROFILES)[number]>('BALANCED');
  const [civDensity, setCivDensity] = useState<number>(1.0);
  const [popDensity, setPopDensity] = useState<number>(1.0);
  const [magicPrevalence, setMagicPrevalence] = useState<number>(1.0);
  const [ancientDensity, setAncientDensity] = useState<number>(1.0);
  const [culturalDiversity, setCulturalDiversity] = useState<number>(1.0);

  const [preview, setPreview] = useState<PreviewPayload | null>(null);
  const [validation, setValidation] = useState<ValidationReport | null>(null);
  const [savedWorldId, setSavedWorldId] = useState<string | null>(null);
  const [busy, setBusy] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const buildPayload = () => ({
    name: name.trim() || null,
    world_seed: worldSeed,
    world_size: worldSize,
    ...(worldSize === 'CUSTOM'
      ? {
          custom_width: Math.max(48, Math.min(240, customWidth || 160)),
          custom_height: Math.max(48, Math.min(240, customHeight || 160)),
        }
      : {}),
    geography_profile: geoProfile,
    civilization_density: civDensity,
    population_density: popDensity,
    magical_prevalence: magicPrevalence,
    ancient_civ_density: ancientDensity,
    cultural_diversity: culturalDiversity,
  });

  const handlePreview = async () => {
    setBusy(true);
    setError(null);
    setSavedWorldId(null);
    try {
      const res = await fetch(`${apiBaseUrl.replace(/\/$/, '')}/worlds/preview`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(buildPayload()),
      });
      if (!res.ok) {
        const detail = await res.text();
        throw new Error(detail || `HTTP ${res.status}`);
      }
      const data = (await res.json()) as { preview: PreviewPayload; validation: ValidationReport };
      setPreview(data.preview);
      setValidation(data.validation);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Preview request failed');
    } finally {
      setBusy(false);
    }
  };

  const handleSave = async () => {
    if (!validation?.valid) return;
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`${apiBaseUrl.replace(/\/$/, '')}/worlds/save`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(buildPayload()),
      });
      if (!res.ok) {
        const detail = await res.text();
        throw new Error(detail || `HTTP ${res.status}`);
      }
      const data = (await res.json()) as {
        world_id: string;
        preview: PreviewPayload;
        validation: ValidationReport;
      };
      setSavedWorldId(data.world_id);
      setPreview(data.preview);
      setValidation(data.validation);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Save failed');
    } finally {
      setBusy(false);
    }
  };

  const handleLaunch = async () => {
    if (!savedWorldId) return;
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`${apiBaseUrl.replace(/\/$/, '')}/worlds/${savedWorldId}/start`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ target_ticks_per_sec: 20.0, auto_start: true }),
      });
      if (!res.ok) {
        const detail = await res.text();
        throw new Error(detail || `HTTP ${res.status}`);
      }
      const data = (await res.json()) as { session_id: string };
      onWorldStarted(data.session_id);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to launch Live Simulation');
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (!preview || !canvasRef.current) return;
    const canvas = canvasRef.current;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const grid = preview.map.biomeGrid;
    const w = preview.map.width;
    const h = preview.map.height;
    const cw = canvas.width;
    const ch = canvas.height;
    ctx.clearRect(0, 0, cw, ch);
    ctx.fillStyle = BIOME_COLORS.OCEAN;
    ctx.fillRect(0, 0, cw, ch);

    if (grid && grid.cells && grid.legend) {
      const cellW = cw / grid.width;
      const cellH = ch / grid.height;
      for (let y = 0; y < grid.height; y++) {
        for (let x = 0; x < grid.width; x++) {
          const idx = Number.parseInt(grid.cells[y * grid.width + x] ?? '0', 36);
          const biome = grid.legend[idx] ?? 'OCEAN';
          ctx.fillStyle = BIOME_COLORS[biome] ?? BIOME_COLORS.PLAINS;
          ctx.fillRect(x * cellW, y * cellH, Math.ceil(cellW), Math.ceil(cellH));
        }
      }
    }

    // Draw initial settlements
    for (const s of preview.settlements) {
      const px = (s.x / w) * cw;
      const py = (s.y / h) * ch;
      ctx.beginPath();
      ctx.arc(px, py, 3.5, 0, Math.PI * 2);
      ctx.fillStyle = '#fbbf24';
      ctx.fill();
      ctx.strokeStyle = '#111827';
      ctx.lineWidth = 1;
      ctx.stroke();
    }
  }, [preview]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Create New World Studio"
    >
      <div
        className="flex max-h-[90vh] w-full max-w-5xl flex-col overflow-hidden rounded-lg border shadow-2xl"
        style={{ backgroundColor: 'var(--bg-panel)', borderColor: 'var(--border-strong)' }}
      >
        <div
          className="flex items-center justify-between border-b px-5 py-3"
          style={{ borderColor: 'var(--border-subtle)' }}
        >
          <div>
            <h2 className="font-atlas text-base font-bold tracking-wide">
              World Generation Studio &amp; Quality Control
            </h2>
            <p className="text-[11px]" style={{ color: 'var(--text-secondary)' }}>
              Configure 8 worldgen parameters, preview Year-0 geography &amp; civilizations, validate quality control, then save &amp; launch Live Simulation.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded p-1.5 hover:bg-black/20"
            aria-label="Close World Creator"
          >
            <CloseIcon className="h-4 w-4" />
          </button>
        </div>

        <div className="grid min-h-0 flex-1 grid-cols-1 gap-4 overflow-y-auto p-5 lg:grid-cols-12">
          {/* Left Column: Step 12.1 8-Parameter Config */}
          <div className="space-y-3 lg:col-span-4">
            <h3 className="text-xs font-bold uppercase tracking-wider" style={{ color: 'var(--accent-gold)' }}>
              1. New World Configuration
            </h3>
            <label className="block text-xs">
              <span className="block text-[11px]" style={{ color: 'var(--text-secondary)' }}>World Name (optional)</span>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder={`World Seed ${worldSeed}`}
                className="mt-1 h-8 w-full rounded border px-2 text-xs"
                style={{ backgroundColor: 'var(--bg-ground)', borderColor: 'var(--border-subtle)', color: 'var(--text-primary)' }}
              />
            </label>

            <div className="flex items-end gap-2">
              <label className="flex-1 text-xs">
                <span className="block text-[11px]" style={{ color: 'var(--text-secondary)' }}>World Seed</span>
                <input
                  type="number"
                  value={worldSeed}
                  onChange={(e) => setWorldSeed(Number(e.target.value) || 1)}
                  className="mt-1 h-8 w-full rounded border px-2 text-xs tabular-nums"
                  style={{ backgroundColor: 'var(--bg-ground)', borderColor: 'var(--border-subtle)', color: 'var(--text-primary)' }}
                />
              </label>
              <button
                type="button"
                onClick={() => setWorldSeed(Math.floor(Math.random() * 90000) + 1000)}
                className="h-8 rounded border px-2.5 text-xs hover:bg-black/15"
                style={{ borderColor: 'var(--border-subtle)' }}
              >
                Random
              </button>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <label className="text-xs">
                <span className="block text-[11px]" style={{ color: 'var(--text-secondary)' }}>World Size</span>
                <select
                  value={worldSize}
                  onChange={(e) => setWorldSize(e.target.value as (typeof WORLD_SIZES)[number])}
                  className="mt-1 h-8 w-full rounded border px-2 text-xs"
                  style={{ backgroundColor: 'var(--bg-ground)', borderColor: 'var(--border-subtle)', color: 'var(--text-primary)' }}
                >
                  <option value="COMPACT">Compact (48×48)</option>
                  <option value="STANDARD">Standard (60×60)</option>
                  <option value="LARGE">Large (80×80)</option>
                  <option value="HUGE">Huge (120×120)</option>
                  <option value="CONTINENTAL">Continental (180×180)</option>
                  <option value="COLOSSAL">Colossal (240×240)</option>
                  <option value="CUSTOM">Custom (48–240)</option>
                </select>
              </label>
              <label className="text-xs">
                <span className="block text-[11px]" style={{ color: 'var(--text-secondary)' }}>Geography Profile</span>
                <select
                  value={geoProfile}
                  onChange={(e) => setGeoProfile(e.target.value as (typeof GEO_PROFILES)[number])}
                  className="mt-1 h-8 w-full rounded border px-2 text-xs"
                  style={{ backgroundColor: 'var(--bg-ground)', borderColor: 'var(--border-subtle)', color: 'var(--text-primary)' }}
                >
                  {GEO_PROFILES.map((p) => (
                    <option key={p} value={p}>{p}</option>
                  ))}
                </select>
              </label>
            </div>
            {worldSize === 'CUSTOM' && (
              <div className="grid grid-cols-2 gap-2">
                <label className="text-xs">
                  <span className="block text-[11px]" style={{ color: 'var(--text-secondary)' }}>Custom Width (48–240)</span>
                  <input
                    type="number"
                    min={48}
                    max={240}
                    value={customWidth}
                    onChange={(e) => setCustomWidth(Math.max(48, Math.min(240, Number(e.target.value) || 48)))}
                    className="mt-1 h-8 w-full rounded border px-2 text-xs tabular-nums"
                    style={{ backgroundColor: 'var(--bg-ground)', borderColor: 'var(--border-subtle)', color: 'var(--text-primary)' }}
                  />
                </label>
                <label className="text-xs">
                  <span className="block text-[11px]" style={{ color: 'var(--text-secondary)' }}>Custom Height (48–240)</span>
                  <input
                    type="number"
                    min={48}
                    max={240}
                    value={customHeight}
                    onChange={(e) => setCustomHeight(Math.max(48, Math.min(240, Number(e.target.value) || 48)))}
                    className="mt-1 h-8 w-full rounded border px-2 text-xs tabular-nums"
                    style={{ backgroundColor: 'var(--bg-ground)', borderColor: 'var(--border-subtle)', color: 'var(--text-primary)' }}
                  />
                </label>
              </div>
            )}

            {(
              [
                ['Civilization Density', civDensity, setCivDensity, 0.5, 2.0],
                ['Population Density', popDensity, setPopDensity, 0.5, 2.0],
                ['Magical Prevalence', magicPrevalence, setMagicPrevalence, 0.25, 2.0],
                ['Ancient Civ Density', ancientDensity, setAncientDensity, 0.25, 1.5],
                ['Cultural Diversity', culturalDiversity, setCulturalDiversity, 0.5, 2.0],
              ] as const
            ).map(([label, val, setter, min, max]) => (
              <label key={label} className="block text-xs">
                <div className="flex justify-between text-[11px]" style={{ color: 'var(--text-secondary)' }}>
                  <span>{label}</span>
                  <span className="tabular-nums font-semibold" style={{ color: 'var(--text-primary)' }}>{val.toFixed(2)}×</span>
                </div>
                <input
                  type="range"
                  min={min}
                  max={max}
                  step={0.05}
                  value={val}
                  onChange={(e) => setter(Number(e.target.value))}
                  className="mt-1 w-full"
                />
              </label>
            ))}

            <button
              type="button"
              disabled={busy}
              onClick={() => void handlePreview()}
              className="h-9 w-full rounded font-semibold text-xs disabled:opacity-50"
              style={{ backgroundColor: 'var(--accent-gold)', color: '#120e07' }}
            >
              {busy ? 'Generating Preview...' : 'Generate World Preview'}
            </button>

            {error && (
              <div className="rounded border border-red-500/50 bg-red-950/40 p-2 text-[11px] text-red-200">
                {error}
              </div>
            )}
          </div>

          {/* Middle Column: Step 12.2 World Preview */}
          <div className="space-y-3 lg:col-span-4">
            <h3 className="text-xs font-bold uppercase tracking-wider" style={{ color: 'var(--accent-gold)' }}>
              2. World Preview
            </h3>
            <canvas
              ref={canvasRef}
              width={280}
              height={280}
              className="w-full rounded border"
              style={{ borderColor: 'var(--border-subtle)', backgroundColor: '#12263a' }}
            />
            {preview ? (
              <div className="space-y-2 text-[11px]">
                <div className="grid grid-cols-2 gap-1.5 rounded border p-2" style={{ borderColor: 'var(--border-subtle)' }}>
                  <div>Settlements: <strong>{preview.summaryCounts.settlements}</strong></div>
                  <div>Civilizations: <strong>{preview.summaryCounts.civilizations}</strong></div>
                  <div>Rivers / Lakes: <strong>{preview.geographicalFeatures.rivers.length}/{preview.geographicalFeatures.lakes.length}</strong></div>
                  <div>Ancient Ruins: <strong>{preview.summaryCounts.ancientRuins}</strong></div>
                </div>
                <div className="max-h-32 overflow-y-auto rounded border p-2" style={{ borderColor: 'var(--border-subtle)' }}>
                  <div className="mb-1 font-semibold">Initial Civilizations</div>
                  {preview.civilizations.slice(0, 8).map((c) => (
                    <div key={c.id} className="truncate">
                      • {c.name} ({c.governmentForm} · {c.race})
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <p className="text-xs" style={{ color: 'var(--text-secondary)' }}>
                Click <strong>Generate World Preview</strong> to inspect biomes, initial settlements, civilizations, and major geographical features.
              </p>
            )}
          </div>

          {/* Right Column: Steps 12.4 & 12.5 Quality Control + Save & Launch */}
          <div className="space-y-3 lg:col-span-4">
            <h3 className="text-xs font-bold uppercase tracking-wider" style={{ color: 'var(--accent-gold)' }}>
              3. Quality Control &amp; Launch
            </h3>
            {validation ? (
              <div className="space-y-2.5 text-xs">
                <div
                  className="rounded border px-3 py-2 font-semibold"
                  style={{
                    borderColor: validation.valid ? '#22c55e' : '#ef4444',
                    color: validation.valid ? '#4ade80' : '#f87171',
                  }}
                >
                  {validation.valid
                    ? `PASSED QUALITY CONTROL (${validation.warning_count} warnings)`
                    : `FAILED QUALITY CONTROL (${validation.error_count} errors)`}
                </div>
                <div className="space-y-1 rounded border p-2 text-[11px]" style={{ borderColor: 'var(--border-subtle)' }}>
                  {Object.entries(validation.category_counts).map(([cat, cnt]) => (
                    <div key={cat} className="flex justify-between">
                      <span>{cat.replace(/_/g, ' ')}</span>
                      <span className="font-semibold tabular-nums">{cnt}</span>
                    </div>
                  ))}
                </div>
                {validation.issues.length > 0 && (
                  <div className="max-h-32 overflow-y-auto rounded border border-red-500/40 p-2 text-[11px]">
                    {validation.issues.slice(0, 8).map((iss, idx) => (
                      <div key={idx} className="mb-1">
                        [{iss.severity}] {iss.code}: {iss.message}
                      </div>
                    ))}
                  </div>
                )}

                <button
                  type="button"
                  disabled={busy || !validation.valid || savedWorldId !== null}
                  onClick={() => void handleSave()}
                  className="h-9 w-full rounded border font-semibold text-xs disabled:opacity-45"
                  style={{ borderColor: 'var(--accent-teal)', color: 'var(--accent-teal)' }}
                >
                  {savedWorldId ? `Saved (${savedWorldId})` : 'Save Validated Initial World'}
                </button>

                <button
                  type="button"
                  disabled={busy || !savedWorldId}
                  onClick={() => void handleLaunch()}
                  className="h-9 w-full rounded font-semibold text-xs disabled:opacity-45"
                  style={{ backgroundColor: '#22c55e', color: '#052e16' }}
                >
                  Launch Live Simulation
                </button>
              </div>
            ) : (
              <p className="text-xs" style={{ color: 'var(--text-secondary)' }}>
                Validation checks canon integrity, geographical placements, relationships, dependencies, duplicate entities, and historical references before allowing Save.
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
