import type { ThemeMode } from '../data/types';

export type RGB = [number, number, number];

/** Canvas colours for the atlas. Parchment by day, night-ink in dark mode. */
export interface AtlasPalette {
  /** Biome fills keyed by biomeGrid legend code. */
  biome: Record<string, RGB>;
  seaShallow: RGB;
  seaDeep: RGB;
  ripple: RGB;
  coast: RGB;
  grain: number;
  ink: string;
  inkSoft: string;
  glyphLight: string;
  glyphShade: string;
  tree: string;
  river: string;
  lake: string;
  corridor: RGB;
  labelContinent: string;
  labelSea: string;
  labelTown: string;
  labelFeature: string;
  halo: string;
  vignette: string;
  select: string;
  danger: string;
  trade: string;
  sea: string;
  smuggled: string;
  migration: string;
  arcane: string;
  ally: string;
  war: string;
  pact: string;
  embassy: string;
}

const PARCHMENT: AtlasPalette = {
  biome: {
    '.': [228, 214, 170],
    F: [196, 199, 146],
    V: [205, 170, 140],
    T: [233, 230, 219],
    C: [234, 219, 172],
    U: [190, 176, 150],
    X: [191, 160, 170],
  },
  seaShallow: [176, 200, 192],
  seaDeep: [124, 160, 166],
  ripple: [92, 124, 128],
  coast: [74, 56, 38],
  grain: 10,
  ink: '#3d2c1c',
  inkSoft: 'rgba(61, 44, 28, 0.55)',
  glyphLight: '#efe3c4',
  glyphShade: '#b49c76',
  tree: '#5d6b3a',
  river: '#5f8a95',
  lake: '#a8c5c2',
  corridor: [150, 52, 38],
  labelContinent: '#4a3622',
  labelSea: '#3f6670',
  labelTown: '#2e2216',
  labelFeature: '#5a4630',
  halo: 'rgba(240, 230, 204, 0.85)',
  vignette: 'rgba(70, 52, 30, 0.38)',
  select: '#9a4a12',
  danger: '#a23526',
  trade: '#a7631a',
  sea: '#256f7c',
  smuggled: '#6c3f8f',
  migration: '#7a5a2a',
  arcane: '#5b3fa0',
  ally: '#2f7a4a',
  war: '#b0291f',
  pact: '#a6801c',
  embassy: '#3d5f87',
};

const NIGHT_INK: AtlasPalette = {
  biome: {
    '.': [52, 58, 44],
    F: [38, 56, 42],
    V: [70, 42, 38],
    T: [64, 72, 82],
    C: [60, 62, 48],
    U: [52, 46, 56],
    X: [62, 40, 66],
  },
  seaShallow: [22, 44, 60],
  seaDeep: [9, 18, 30],
  ripple: [70, 104, 124],
  coast: [204, 180, 132],
  grain: 7,
  ink: '#d8c49a',
  inkSoft: 'rgba(216, 196, 154, 0.5)',
  glyphLight: '#7d7a68',
  glyphShade: '#3b3a31',
  tree: '#7f9a6a',
  river: '#5f97b0',
  lake: '#1f3e52',
  corridor: [214, 92, 64],
  labelContinent: '#e8d7ad',
  labelSea: '#8fb8c8',
  labelTown: '#f0e4c6',
  labelFeature: '#c9b48a',
  halo: 'rgba(10, 16, 24, 0.8)',
  vignette: 'rgba(0, 0, 0, 0.55)',
  select: '#f0b24a',
  danger: '#e0644a',
  trade: '#e3a44c',
  sea: '#4fc3d4',
  smuggled: '#b78ae6',
  migration: '#d8b878',
  arcane: '#a98bf0',
  ally: '#5fc98a',
  war: '#ef5b4c',
  pact: '#e6c25a',
  embassy: '#7fa8e0',
};

export const atlasPalette = (theme: ThemeMode): AtlasPalette => (theme === 'dark' ? NIGHT_INK : PARCHMENT);

export const rgb = (c: RGB, a = 1) => `rgba(${c[0]}, ${c[1]}, ${c[2]}, ${a})`;

/** Stable realm colour per faction name (FNV-1a hue). */
export function realmColor(name: string, theme: ThemeMode, alpha = 1): string {
  let h = 2166136261;
  for (let i = 0; i < name.length; i++) {
    h ^= name.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  const hue = (h >>> 0) % 360;
  return theme === 'dark' ? `hsla(${hue}, 55%, 58%, ${alpha})` : `hsla(${hue}, 52%, 42%, ${alpha})`;
}

export const ATLAS_FONT = "'Cinzel', 'Cormorant Garamond', Georgia, serif";
export const UI_FONT = "'Plus Jakarta Sans', system-ui, sans-serif";
