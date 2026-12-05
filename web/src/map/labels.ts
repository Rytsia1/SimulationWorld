export type Rect = [number, number, number, number];

export interface LabelReq {
  text: string;
  /** Anchor in screen pixels. */
  x: number;
  y: number;
  font: string;
  color: string;
  halo: string;
  /** Higher places first. */
  priority: number;
  /** 0: centred on the anchor (area names). >0: point label set beside a symbol of this radius. */
  offset: number;
}

const overlaps = (a: Rect, b: Rect) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1];

/** Letter-space display caps without relying on canvas letterSpacing support. */
export const spaced = (s: string, gap = ' ') => s.toUpperCase().split('').join(gap);

/**
 * Greedy collision-aware placement: highest priority first, each point label tries right, left,
 * above and below its symbol; anything that would overlap a placed label or an obstacle is dropped.
 */
export function placeLabels(
  ctx: CanvasRenderingContext2D,
  reqs: LabelReq[],
  obstacles: Rect[],
  viewW: number,
  viewH: number,
): void {
  const placed: Rect[] = [];
  const sorted = [...reqs].sort((a, b) => b.priority - a.priority);
  ctx.save();
  ctx.textBaseline = 'middle';
  ctx.lineJoin = 'round';
  for (const r of sorted) {
    ctx.font = r.font;
    const w = ctx.measureText(r.text).width;
    const h = parseFloat(/(\d+(?:\.\d+)?)px/.exec(r.font)?.[1] ?? '11') * 1.15;
    const gap = r.offset + 3;
    const candidates: Array<[number, number]> =
      r.offset === 0
        ? [
            [r.x - w / 2, r.y],
            [r.x - w / 2, r.y - h],
            [r.x - w / 2, r.y + h],
          ]
        : [
            [r.x + gap, r.y],
            [r.x - gap - w, r.y],
            [r.x - w / 2, r.y - gap - h / 2],
            [r.x - w / 2, r.y + gap + h / 2],
          ];
    for (const [lx, ly] of candidates) {
      const box: Rect = [lx - 2, ly - h / 2, lx + w + 2, ly + h / 2];
      if (box[0] < 0 || box[1] < 0 || box[2] > viewW || box[3] > viewH) continue;
      // Continent and realm names (priority >= 90) may run over town icons, as on printed atlases.
      const area = r.priority >= 90;
      if (placed.some((p) => overlaps(p, box)) || (!area && obstacles.some((o) => overlaps(o, box)))) continue;
      placed.push(box);
      ctx.globalAlpha = area ? 0.82 : 1;
      ctx.textAlign = 'left';
      ctx.strokeStyle = r.halo;
      ctx.lineWidth = 3;
      ctx.strokeText(r.text, lx, ly);
      ctx.fillStyle = r.color;
      ctx.fillText(r.text, lx, ly);
      break;
    }
  }
  ctx.restore();
}
