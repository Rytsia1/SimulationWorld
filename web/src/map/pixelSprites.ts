import { PAL, SPRITES } from './pixelSpritesData';

export type SpriteId = keyof typeof SPRITES;

export const spriteFrames = (id: SpriteId) => SPRITES[id].length;
export const spriteGrid = (id: SpriteId) => SPRITES[id][0].length;

/**
 * On-screen size (CSS px) for a sprite of `grid` pixels aimed at `target` CSS px. Snapped to whole device
 * pixels per sprite pixel so it stays crisp; 0 means it would be under one device pixel per sprite pixel.
 */
export const spritePx = (grid: number, target: number, dpr: number) => (Math.round((target * dpr) / grid) / dpr) * grid;

const cache = new Map<string, HTMLCanvasElement>();

/** Bake one frame to a canvas (1 px per sprite pixel; +1 px border when a halo is drawn around it). */
function bake(id: SpriteId, frame: number, banner: string, halo: string | null): HTMLCanvasElement {
  const key = `${id}|${frame}|${banner}|${halo ?? ''}`;
  const hit = cache.get(key);
  if (hit) return hit;
  const rows = SPRITES[id][frame];
  const pad = halo ? 1 : 0;
  const h = rows.length;
  const w = rows[0].length;
  const c = document.createElement('canvas');
  c.width = w + pad * 2;
  c.height = h + pad * 2;
  const ctx = c.getContext('2d')!;
  const solid = (x: number, y: number) => y >= 0 && y < h && x >= 0 && x < w && rows[y][x] !== '.';
  for (let y = -pad; y < h + pad; y++) {
    for (let x = -pad; x < w + pad; x++) {
      const ch = solid(x, y) ? rows[y][x] : '.';
      if (ch === '.') {
        if (halo && (solid(x - 1, y) || solid(x + 1, y) || solid(x, y - 1) || solid(x, y + 1))) {
          ctx.fillStyle = halo;
          ctx.fillRect(x + pad, y + pad, 1, 1);
        }
        continue;
      }
      if (ch === 'B' || ch === 'b') {
        ctx.fillStyle = banner;
        ctx.fillRect(x + pad, y + pad, 1, 1);
        if (ch === 'b') {
          ctx.fillStyle = 'rgba(24, 14, 44, 0.42)';
          ctx.fillRect(x + pad, y + pad, 1, 1);
        }
        continue;
      }
      const [r, g, b] = PAL[ch];
      ctx.fillStyle = `rgb(${r},${g},${b})`;
      ctx.fillRect(x + pad, y + pad, 1, 1);
    }
  }
  cache.set(key, c);
  return c;
}

const urls = new Map<string, string>();
/** A sprite frame as a PNG data URL, for showing map sprites in HTML (the legend). */
export function spriteDataUrl(id: SpriteId, banner = '#9a948a'): string {
  const key = `${id}|${banner}`;
  let url = urls.get(key);
  if (!url) {
    url = bake(id, 0, banner, null).toDataURL();
    urls.set(key, url);
  }
  return url;
}

export interface SpriteOpts {
  frame?: number;
  banner?: string;
  /** Colour of a 1 px rim around the outline, so dark sprites read on the night map. */
  halo?: string | null;
  flip?: boolean;
}

/** Draw a sprite centred on (cx, cy) at `size` CSS px (from spritePx). */
export function drawPixelSprite(ctx: CanvasRenderingContext2D, id: SpriteId, cx: number, cy: number, size: number, o: SpriteOpts = {}): void {
  if (size <= 0) return;
  const frames = SPRITES[id];
  const img = bake(id, (o.frame ?? 0) % frames.length, o.banner ?? '#8a8a8a', o.halo ?? null);
  const k = size / frames[0][0].length;
  const w = img.width * k;
  const h = img.height * k;
  // Snap the top-left corner to the device-pixel grid so every sprite pixel lands on whole device pixels.
  const dpr = ctx.getTransform().a || 1;
  const x = Math.round((cx - w / 2) * dpr) / dpr;
  const y = Math.round((cy - h / 2) * dpr) / dpr;
  const smooth = ctx.imageSmoothingEnabled;
  ctx.imageSmoothingEnabled = false;
  if (o.flip) {
    ctx.save();
    ctx.translate(x + w, y);
    ctx.scale(-1, 1);
    ctx.drawImage(img, 0, 0, w, h);
    ctx.restore();
  } else {
    ctx.drawImage(img, x, y, w, h);
  }
  ctx.imageSmoothingEnabled = smooth;
}
