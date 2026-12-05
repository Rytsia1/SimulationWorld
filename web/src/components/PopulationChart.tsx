import { memo, useEffect, useRef } from 'react';
import type { SnapshotFrame, ThemeMode } from '../data/types';

interface PopulationChartProps {
  snapshots: SnapshotFrame[];
  currentYear: number;
  maxYear: number;
  theme: ThemeMode;
  onSeekYear: (year: number) => void;
}

/**
 * Dual-axis HTML5 Canvas area/line chart comparing Human Population (left axis)
 * against Global Dragon Brood Threat (right axis), with interactive click/drag seeking.
 */
export const PopulationChart = memo(function PopulationChart({
  snapshots,
  currentYear,
  maxYear,
  theme,
  onSeekYear,
}: PopulationChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const scrubbingRef = useRef(false);

  useEffect(() => {
    const canvas = canvasRef.current;
    const container = containerRef.current;
    if (!canvas || !container) return;

    const width = Math.max(220, container.clientWidth);
    const height = Math.max(92, container.clientHeight);
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.floor(width * dpr);
    canvas.height = Math.floor(height * dpr);
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const isDark = theme === 'dark';
    ctx.clearRect(0, 0, width, height);

    if (snapshots.length < 2) return;

    const padL = 8;
    const padR = 8;
    const padT = 10;
    const padB = 14;
    const plotW = width - padL - padR;
    const plotH = height - padT - padB;

    const peakPop = Math.max(100, ...snapshots.map((s) => s.totalPopulation));
    const peakDragons = Math.max(60, ...snapshots.map((s) => s.dragonPopulation));
    const spanYear = Math.max(1, maxYear);

    const sx = (yr: number) => padL + (yr / spanYear) * plotW;
    const syPop = (pop: number) => padT + plotH - (pop / peakPop) * plotH;
    const syDragon = (d: number) => padT + plotH - (d / peakDragons) * plotH;

    // 1. Subtle gold band for active Dragonbond eras
    ctx.fillStyle = isDark ? 'rgba(212, 162, 76, 0.14)' : 'rgba(140, 90, 16, 0.13)';
    let inBand = false;
    let bandStart = 0;
    for (const s of snapshots) {
      if (s.dragonbondHouses > 0 && !inBand) {
        inBand = true;
        bandStart = s.year;
      } else if (s.dragonbondHouses === 0 && inBand) {
        inBand = false;
        ctx.fillRect(sx(bandStart), padT, Math.max(1.5, sx(s.year) - sx(bandStart)), plotH);
      }
    }
    if (inBand) {
      ctx.fillRect(sx(bandStart), padT, Math.max(1.5, sx(spanYear) - sx(bandStart)), plotH);
    }

    // Horizontal baseline & mid-line
    ctx.strokeStyle = isDark ? 'rgba(148, 163, 184, 0.12)' : 'rgba(105, 86, 60, 0.16)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(padL, padT + plotH);
    ctx.lineTo(padL + plotW, padT + plotH);
    ctx.moveTo(padL, padT + plotH * 0.5);
    ctx.lineTo(padL + plotW, padT + plotH * 0.5);
    ctx.stroke();

    // Downsample evenly for crisp rendering on 10,000-year runs
    const step = Math.max(1, Math.floor(snapshots.length / 280));
    const pts: SnapshotFrame[] = [];
    for (let i = 0; i < snapshots.length; i += step) {
      pts.push(snapshots[i]);
    }
    if (pts[pts.length - 1] !== snapshots[snapshots.length - 1]) {
      pts.push(snapshots[snapshots.length - 1]);
    }

    // 2. Human population filled area + line (Teal)
    const tealStroke = isDark ? '#48b39a' : '#1b6957';
    const tealFill = isDark ? 'rgba(72, 179, 154, 0.22)' : 'rgba(27, 105, 87, 0.18)';
    ctx.beginPath();
    ctx.moveTo(sx(pts[0].year), padT + plotH);
    for (const p of pts) {
      ctx.lineTo(sx(p.year), syPop(p.totalPopulation));
    }
    ctx.lineTo(sx(pts[pts.length - 1].year), padT + plotH);
    ctx.closePath();
    ctx.fillStyle = tealFill;
    ctx.fill();

    ctx.beginPath();
    pts.forEach((p, idx) => {
      const x = sx(p.year);
      const y = syPop(p.totalPopulation);
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.strokeStyle = tealStroke;
    ctx.lineWidth = 1.8;
    ctx.stroke();

    // 3. Global Dragon Brood Threat line (Crimson)
    ctx.beginPath();
    pts.forEach((p, idx) => {
      const x = sx(p.year);
      const y = syDragon(p.dragonPopulation);
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.strokeStyle = isDark ? '#e04f47' : '#ad2824';
    ctx.lineWidth = 1.4;
    ctx.stroke();

    // 4. Current year playhead
    const playX = sx(currentYear);
    ctx.strokeStyle = isDark ? '#d4a24c' : '#8c5a10';
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.moveTo(playX, padT - 3);
    ctx.lineTo(playX, padT + plotH + 2);
    ctx.stroke();

    ctx.fillStyle = isDark ? '#d4a24c' : '#8c5a10';
    ctx.beginPath();
    ctx.arc(playX, padT - 3, 3, 0, Math.PI * 2);
    ctx.fill();
  }, [snapshots, currentYear, maxYear, theme]);

  const seekFromPointer = (clientX: number) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const frac = Math.max(0, Math.min(1, (clientX - rect.left - 8) / Math.max(1, rect.width - 16)));
    onSeekYear(Math.round(frac * maxYear));
  };

  return (
    <div ref={containerRef} className="h-24 w-full">
      <canvas
        ref={canvasRef}
        className="block h-full w-full cursor-ew-resize"
        onPointerDown={(e) => {
          scrubbingRef.current = true;
          e.currentTarget.setPointerCapture(e.pointerId);
          seekFromPointer(e.clientX);
        }}
        onPointerMove={(e) => {
          if (scrubbingRef.current) seekFromPointer(e.clientX);
        }}
        onPointerUp={() => {
          scrubbingRef.current = false;
        }}
        aria-label="Human population versus wild dragon brood over time. Click or drag to scrub timeline."
      />
    </div>
  );
});
