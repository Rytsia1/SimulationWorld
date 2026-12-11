// Pixel-art UI images: race portraits (32x32, public/assets/portraits, drawn by art-preview/portraits.js)
// and biome banners (120x40, public/assets/biomes, drawn by art-preview/banners.js).

import { spriteDataUrl, spriteGrid, type SpriteId } from '../map/pixelSprites';

export type BadgeId =
  | 'crown' | 'swords' | 'crystal' | 'dragon' | 'ruins' | 'skull'
  | 'halo' | 'relic' | 'dagger' | 'horns' | 'mask' | 'moon' | 'scale';

/** 12x12 pixel badge (art-preview/icons.js) shown at 1x beside text. */
export function PixelIcon({ name, title }: { name: BadgeId; title?: string }) {
  return (
    <img
      src={`assets/icons/${name}.png`}
      width={12}
      height={12}
      alt={title ?? ''}
      aria-hidden={title ? undefined : true}
      className="inline-block shrink-0 align-[-2px]"
      style={{ imageRendering: 'pixelated' }}
    />
  );
}

/** A map sprite at 1x, for the legend, so it shows exactly what the map draws. */
export function SpriteIcon({ id, banner }: { id: SpriteId; banner?: string }) {
  const n = spriteGrid(id);
  return <img src={spriteDataUrl(id, banner)} width={n} height={n} alt="" aria-hidden="true" style={{ imageRendering: 'pixelated' }} />;
}

export type BiomeBannerId = 'coastal' | 'plains' | 'forest' | 'volcanic' | 'tundra' | 'underground';

/** Banner for a settlement biome: simulation enums (COASTAL...) and descriptive names (Safe Coast...) alike. */
export function biomeBannerId(biome: string | null | undefined): BiomeBannerId {
  const b = (biome ?? '').toLowerCase();
  if (/coast|sea|shore|isle|harbo/.test(b)) return 'coastal';
  if (/volcan|dragon|ash|ember|corrupt|waste/.test(b)) return 'volcanic';
  if (/forest|wood|grove|glade/.test(b)) return 'forest';
  if (/underground|ruin|cave|deep|sunken|under/.test(b)) return 'underground';
  if (/tundra|snow|frost|ice|highland|peak|mountain/.test(b)) return 'tundra';
  return 'plains';
}

/** Full-width biome banner, scaled with hard pixels. */
export function BiomeBanner({ biome }: { biome: string | null | undefined }) {
  const id = biomeBannerId(biome);
  return (
    <img
      src={`assets/biomes/${id}.png`}
      alt={`${id} landscape`}
      className="block w-full rounded-t"
      style={{ imageRendering: 'pixelated', aspectRatio: '3 / 1' }}
    />
  );
}

export type PortraitId =
  | 'human' | 'elf' | 'dwarf' | 'dragonborn' | 'halfling' | 'tiefling' | 'lich'
  | 'aasimar' | 'orc' | 'demon' | 'devil' | 'angel' | 'ascended' | 'vampire' | 'lycan';

export interface PortraitOpts {
  lich?: boolean;
  /** Completed MORTAL_ASCENSION or carries the Ascended flag. */
  ascended?: boolean;
  /** Visible supernatural affliction: 'VAMPIRE' or 'LYCANTHROPE' (werewolf, werebear...). */
  affliction?: string | null;
  /** Planar standing, e.g. 'ARCHANGEL', 'ARCHDEVIL', 'DEMON_LORD'. */
  planarRole?: string | null;
}

/**
 * Closest portrait. Identity overrides race in this order: ascended, lich, vampire/lycan, planar being, then race
 * (subraces and half-races fold into their parent look). The second argument may still be the old `isLich` flag.
 */
export function portraitId(race: string | null | undefined, opts: boolean | PortraitOpts = {}): PortraitId {
  const o: PortraitOpts = typeof opts === 'boolean' ? { lich: opts } : opts;
  if (o.ascended) return 'ascended';
  const r = `${race ?? ''} ${o.planarRole ?? ''}`.toLowerCase();
  if (o.lich || r.includes('lich') || r.includes('undead')) return 'lich';
  const aff = (o.affliction ?? '').toLowerCase();
  if (aff.includes('vampire')) return 'vampire';
  if (aff.includes('lycan') || aff.includes('were')) return 'lycan';
  if (/angel|celestial/.test(r)) return 'angel';
  if (/devil|hell/.test(r)) return 'devil';
  if (/demon|cambion|abyss/.test(r)) return 'demon';
  if (r.includes('aasimar')) return 'aasimar';
  if (r.includes('orc')) return 'orc';
  if (r.includes('elf')) return 'elf';
  if (r.includes('dwarf')) return 'dwarf';
  if (r.includes('dragonborn')) return 'dragonborn';
  if (r.includes('halfling')) return 'halfling';
  if (r.includes('tiefling')) return 'tiefling';
  return 'human';
}

/** Framed portrait, scaled with hard pixels; keep `size` a multiple of 32 so every art pixel is the same size. */
export function PixelPortrait({
  race,
  lich = false,
  ascended = false,
  affliction = null,
  planarRole = null,
  portraitOverride,
  size = 64,
}: {
  race: string | null | undefined;
  lich?: boolean;
  ascended?: boolean;
  affliction?: string | null;
  planarRole?: string | null;
  portraitOverride?: PortraitId;
  size?: number;
}) {
  const id = portraitOverride ?? portraitId(race, { lich, ascended, affliction, planarRole });
  return (
    <img
      src={`assets/portraits/${id}.png`}
      width={size}
      height={size}
      alt={`${id} portrait`}
      className="shrink-0 rounded border"
      style={{ imageRendering: 'pixelated', backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border-strong)' }}
    />
  );
}
