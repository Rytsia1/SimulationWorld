import { useState, type ReactNode } from 'react';
import type { ThemeMode } from '../data/types';
import type { Insets } from '../map/geometry';
import type { MapLayers, MapMode } from '../map/overlays';
import { atlasPalette, rgb } from '../map/theme';
import { CompassIcon } from './Icons';
import { SpriteIcon } from './PixelPortrait';

export interface RealmSwatch {
  name: string;
  color: string;
}

export interface MapSearchResult {
  id: string;
  label: string;
  sublabel: string;
  kind: 'settlement' | 'ruin' | 'notable';
  x: number;
  y: number;
  settlementId?: number;
  notableId?: number;
}

interface MapHudProps {
  mode: MapMode;
  layers: MapLayers;
  theme: ThemeMode;
  insets: Insets;
  zoomPct: number;
  realms: RealmSwatch[];
  searchItems?: MapSearchResult[];
  onMode: (mode: MapMode) => void;
  onLayers: (layers: MapLayers) => void;
  onZoom: (factor: number) => void;
  onFit: () => void;
  onSelectSearchResult?: (item: MapSearchResult) => void;
}

const MODES: Array<[MapMode, string]> = [
  ['terrain', 'Terrain'],
  ['political', 'Political'],
  ['trade', 'Trade & Sea'],
  ['diplomacy', 'Diplomacy'],
];

const NOTABLES_TOGGLE: [keyof MapLayers, string] = ['notables', 'Notable people (shield badges)'];
const ATMOSPHERE_TOGGLE: [keyof MapLayers, string] = ['atmosphere', 'Atmosphere & VFX (clouds, dragons, fires)'];

const MODE_LAYERS: Partial<Record<MapMode, Array<[keyof MapLayers, string]>>> = {
  political: [NOTABLES_TOGGLE, ATMOSPHERE_TOGGLE],
  diplomacy: [NOTABLES_TOGGLE, ATMOSPHERE_TOGGLE],
  terrain: [
    ATMOSPHERE_TOGGLE,
    ['arcane', 'Arcane (rifts, ley lines, zones)'],
    ['dungeons', 'Dungeons & lairs'],
    ['institutions', 'Ancient ruins & institutions'],
    ['adventurers', 'Adventurers & quests'],
    NOTABLES_TOGGLE,
  ],
  trade: [
    ['lanes', 'Sea lanes'],
    ['ships', 'Ships & envoys'],
    ['migrations', 'Migrations'],
    NOTABLES_TOGGLE,
    ATMOSPHERE_TOGGLE,
  ],
};

function Line({ color, dash, width = 2 }: { color: string; dash?: string; width?: number }) {
  return (
    <svg width="26" height="10" aria-hidden="true">
      <line x1="2" y1="5" x2="24" y2="5" stroke={color} strokeWidth={width} strokeDasharray={dash} strokeLinecap="round" />
    </svg>
  );
}

function Row({ icon, children }: { icon: ReactNode; children: ReactNode }) {
  return (
    <li className="flex items-center gap-2">
      <span className="flex w-[26px] justify-center">{icon}</span>
      <span>{children}</span>
    </li>
  );
}

function Legend({ mode, theme, realms }: { mode: MapMode; theme: ThemeMode; realms: RealmSwatch[] }) {
  const pal = atlasPalette(theme);
  if (mode === 'political') {
    return (
      <ul className="space-y-1">
        {realms.slice(0, 8).map((r) => (
          <Row key={r.name} icon={<span className="block h-3 w-5 rounded-sm" style={{ background: r.color, opacity: 0.75 }} />}>
            {r.name}
          </Row>
        ))}
        {realms.length === 0 && <li style={{ color: 'var(--text-muted)' }}>No realms hold land yet</li>}
        <Row icon={<SpriteIcon id="capital" banner={pal.select} />}>Capital</Row>
      </ul>
    );
  }
  if (mode === 'trade') {
    return (
      <ul className="space-y-1">
        <Row icon={<Line color={pal.trade} />}>Land trade route</Row>
        <Row icon={<Line color={pal.sea} dash="7 4" />}>Sea trade route</Row>
        <Row icon={<Line color={pal.danger} dash="4 4" />}>Disrupted route</Row>
        <Row icon={<Line color={pal.smuggled} dash="4 4" />}>Smuggling</Row>
        <Row icon={<Line color={pal.sea} dash="1 5" width={1.5} />}>Sea lane</Row>
        <Row icon={<Line color={pal.migration} />}>Migration (arrow = destination)</Row>
      </ul>
    );
  }
  if (mode === 'diplomacy') {
    return (
      <ul className="space-y-1">
        <Row icon={<Line color={pal.ally} />}>Alliance</Row>
        <Row icon={<Line color={pal.war} width={2.5} />}>War</Row>
        <Row icon={<Line color={pal.pact} dash="6 3" />}>Trade pact</Row>
        <Row icon={<Line color={pal.embassy} dash="1 3" />}>Embassy</Row>
        <Row icon={<span style={{ color: pal.war }}>✕</span>}>Embargo</Row>
        <Row icon={<SpriteIcon id="caravan" banner="#e6b832" />}>Envoy en route</Row>
      </ul>
    );
  }
  return (
    <ul className="space-y-1">
      <Row icon={<SpriteIcon id="capital" banner={pal.select} />}>Capital (flies its realm's colours)</Row>
      <Row icon={<SpriteIcon id="city_human" banner={pal.select} />}>City (styled by race)</Row>
      <Row icon={<SpriteIcon id="town" banner={pal.select} />}>Town</Row>
      <Row icon={<SpriteIcon id="village" />}>Village</Row>
      <Row icon={<SpriteIcon id="ruin" />}>Ruins</Row>
      <Row icon={<SpriteIcon id="dungeon" />}>Dungeon</Row>
      <Row icon={<SpriteIcon id="rift" />}>Abyssal Rift</Row>
      <Row icon={<SpriteIcon id="lm_peak" />}>Natural landmark</Row>
      <Row icon={<SpriteIcon id="scar_arcane_crater" />}>Terrain scar (battle, cataclysm)</Row>
      <Row icon={<SpriteIcon id="celestial_host" />}>Celestial Host</Row>
      <Row icon={<SpriteIcon id="ship_corsair" />}>Pirate haven</Row>
      <Row icon={<span className="block h-3 w-2.5 rounded-b-full border-2" style={{ borderColor: pal.ink, background: pal.select }} />}>Notable person</Row>
      <Row icon={<Line color={pal.river} width={2.5} />}>River</Row>
      <Row
        icon={
          <span
            className="block h-3 w-5 rounded-sm"
            style={{ background: `repeating-linear-gradient(45deg, ${rgb(pal.corridor, 0.55)} 0 1.5px, transparent 1.5px 5px)` }}
          />
        }
      >
        Ash Corridor (danger)
      </Row>
    </ul>
  );
}

export function MapHud({
  mode,
  layers,
  theme,
  insets,
  zoomPct,
  realms,
  searchItems = [],
  onMode,
  onLayers,
  onZoom,
  onFit,
  onSelectSearchResult,
}: MapHudProps) {
  const [layersOpen, setLayersOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchFocused, setSearchFocused] = useState(false);
  // Short screens start with the legend folded so it does not cover the map.
  const [legendOpen, setLegendOpen] = useState(() => window.innerHeight >= 900);
  const toggles = MODE_LAYERS[mode];

  const q = searchQuery.trim().toLowerCase();
  const matches = q
    ? searchItems
        .filter((it) => it.label.toLowerCase().includes(q) || it.sublabel.toLowerCase().includes(q))
        .slice(0, 8)
    : [];

  return (
    <>
      <div className="absolute z-10 flex flex-col items-start gap-2" style={{ top: insets.top + 12, left: insets.left + 12 }}>
        <div role="radiogroup" aria-label="Map mode" className="hud-glass flex rounded-lg p-0.5 text-xs font-semibold">
          {MODES.map(([key, label]) => (
            <button
              key={key}
              type="button"
              role="radio"
              aria-checked={mode === key}
              onClick={() => onMode(key)}
              className="rounded-md px-3 py-1.5 transition-colors"
              style={
                mode === key
                  ? { background: 'var(--accent-gold-bg)', color: 'var(--accent-gold)', boxShadow: 'inset 0 0 0 1px var(--accent-gold)' }
                  : { color: 'var(--text-secondary)' }
              }
            >
              {label}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {toggles && (
            <div className="relative">
              <button
                type="button"
                aria-expanded={layersOpen}
                onClick={() => setLayersOpen((v) => !v)}
                className="hud-glass rounded-md px-3 py-1.5 text-xs font-medium"
              >
                Layers {layersOpen ? '▴' : '▾'}
              </button>
              {layersOpen && (
                <div className="hud-glass absolute left-0 top-full mt-1 w-64 space-y-1.5 rounded-lg p-3 text-xs">
                  {toggles.map(([key, label]) => (
                    <label key={key} className="flex cursor-pointer items-center gap-2">
                      <input
                        type="checkbox"
                        checked={layers[key]}
                        onChange={() => onLayers({ ...layers, [key]: !layers[key] })}
                        className="accent-[var(--accent-gold)]"
                      />
                      {label}
                    </label>
                  ))}
                </div>
              )}
            </div>
          )}

          {searchItems.length > 0 && onSelectSearchResult && (
            <div className="relative">
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onFocus={() => setSearchFocused(true)}
                onBlur={() => setTimeout(() => setSearchFocused(false), 160)}
                placeholder="Jump to city, realm, ruin..."
                aria-label="Search map locations"
                className="hud-glass h-8 w-52 rounded-md px-2.5 text-xs outline-none"
                style={{ color: 'var(--text-primary)' }}
              />
              {searchFocused && q.length > 0 && (
                <div
                  className="hud-glass absolute left-0 top-full mt-1 w-64 overflow-hidden rounded-lg border text-xs shadow-lg"
                  style={{ borderColor: 'var(--border-strong)' }}
                >
                  {matches.length === 0 ? (
                    <div className="px-3 py-2 text-[11px]" style={{ color: 'var(--text-muted)' }}>
                      No matching locations
                    </div>
                  ) : (
                    matches.map((m) => (
                      <button
                        key={m.id}
                        type="button"
                        onMouseDown={(e) => {
                          e.preventDefault();
                          onSelectSearchResult(m);
                          setSearchQuery('');
                          setSearchFocused(false);
                        }}
                        className="flex w-full items-baseline justify-between gap-2 border-b px-3 py-1.5 text-left last:border-b-0 hover:bg-black/15"
                        style={{ borderColor: 'var(--border-subtle)' }}
                      >
                        <span className="truncate font-semibold" style={{ color: 'var(--text-primary)' }}>
                          {m.label}
                        </span>
                        <span className="shrink-0 text-[10px]" style={{ color: 'var(--text-muted)' }}>
                          {m.sublabel}
                        </span>
                      </button>
                    ))
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      <div className="absolute z-10 flex flex-col items-end gap-2" style={{ right: insets.right + 12, bottom: insets.bottom + 12 }}>
        <div className="flex items-center gap-2">
          <div className="hud-glass flex h-10 w-10 flex-col items-center justify-center rounded-full" title="North">
            <span className="font-atlas text-[8px] font-bold leading-none" style={{ color: 'var(--accent-gold)' }}>
              N
            </span>
            <CompassIcon className="h-6 w-6" />
          </div>
          <div className="hud-glass flex items-center rounded-lg text-xs">
            <button type="button" onClick={() => onZoom(1 / 1.25)} aria-label="Zoom out" className="h-8 w-8 font-semibold">
              −
            </button>
            <span className="w-11 text-center tabular-nums text-[11px]" style={{ color: 'var(--text-secondary)' }}>
              {zoomPct}%
            </span>
            <button type="button" onClick={() => onZoom(1.25)} aria-label="Zoom in" className="h-8 w-8 font-semibold">
              +
            </button>
            <button type="button" onClick={onFit} className="h-8 border-l px-2.5 text-[11px] font-medium" style={{ borderColor: 'var(--border-subtle)' }}>
              Fit
            </button>
          </div>
        </div>
        <section className="hud-glass w-60 rounded-lg text-[11px]" aria-label="Map legend">
          <button
            type="button"
            onClick={() => setLegendOpen((v) => !v)}
            aria-expanded={legendOpen}
            className="font-atlas flex w-full items-center justify-between px-3 py-2 text-[11px] font-bold tracking-wider"
            style={{ color: 'var(--accent-gold)' }}
          >
            LEGEND <span aria-hidden="true">{legendOpen ? '▾' : '▴'}</span>
          </button>
          {legendOpen && (
            <div className="px-3 pb-3" style={{ color: 'var(--text-secondary)' }}>
              <Legend mode={mode} theme={theme} realms={realms} />
            </div>
          )}
        </section>
      </div>
    </>
  );
}
