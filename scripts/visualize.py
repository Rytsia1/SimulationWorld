"""Standalone visualizer: generates a zero-dependency HTML+SVG report (and optional PNGs via matplotlib)."""

from __future__ import annotations

import argparse
import html
import math
import sys
from pathlib import Path
from typing import Any

# Allow running directly as `python scripts/visualize.py <db>` without editable install
REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from simworld.storage import load_events, load_map_data, load_run_meta, load_snapshots  # noqa: E402

BIOME_COLORS: dict[str, str] = {
    "COASTAL": "#38bdf8",
    "PLAINS": "#84cc16",
    "FOREST": "#22c55e",
    "TUNDRA": "#cbd5e1",
    "UNDERGROUND": "#818cf8",
    "VOLCANIC": "#ef4444",
    "CORRUPTED_WASTELAND": "#c026d3",
    "OCEAN": "#0b1120",
}

TERRAIN_CHAR_FILL: dict[str, str] = {
    "~": "#0b1120",
    ".": "#1c2822",
    "F": "#153224",
    "V": "#3a1b1b",
    "T": "#283546",
    "C": "#1b3640",
    "U": "#251f38",
    "X": "#361830",
}


def _build_population_svg(
    snapshots: list[dict[str, Any]],
    turning_events: list[dict[str, Any]],
    width: int = 920,
    height: int = 340,
) -> str:
    if not snapshots:
        return "<p>No snapshot telemetry available.</p>"

    pad_l, pad_r, pad_t, pad_b = 72, 28, 28, 46
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b

    max_year = max(1, snapshots[-1]["year"])
    max_pop = max(100, max(s["total_population"] for s in snapshots))
    # Nice rounded ceiling for y-axis
    magnitude = 10 ** max(1, int(math.log10(max_pop)))
    y_max = int(math.ceil(max_pop / (magnitude / 2)) * (magnitude / 2))

    def sx(year: int) -> float:
        return pad_l + (year / max_year) * plot_w

    def sy(pop: int) -> float:
        return pad_t + plot_h - (pop / max(y_max, 1)) * plot_h

    parts: list[str] = [
        f'<svg viewBox="0 0 {width} {height}" class="chart-svg" role="img" aria-label="Population Timeline">',
        '<defs>',
        '<linearGradient id="popGrad" x1="0" y1="0" x2="0" y2="1">',
        '<stop offset="0%" stop-color="#38bdf8" stop-opacity="0.38"/>',
        '<stop offset="100%" stop-color="#38bdf8" stop-opacity="0.02"/>',
        '</linearGradient>',
        '</defs>',
    ]

    # Shaded Dragonbond active era bands
    in_era = False
    era_start = 0
    for sn in snapshots:
        active = sn["dragonbond_houses"] > 0
        if active and not in_era:
            in_era = True
            era_start = sn["year"]
        elif not active and in_era:
            in_era = False
            x1, x2 = sx(era_start), sx(sn["year"])
            parts.append(
                f'<rect x="{x1:.1f}" y="{pad_t}" width="{max(1.5, x2 - x1):.1f}" height="{plot_h}" '
                f'fill="#f59e0b" fill-opacity="0.12"/>'
            )
    if in_era:
        x1, x2 = sx(era_start), sx(max_year)
        parts.append(
            f'<rect x="{x1:.1f}" y="{pad_t}" width="{max(1.5, x2 - x1):.1f}" height="{plot_h}" '
            f'fill="#f59e0b" fill-opacity="0.12"/>'
        )

    # Horizontal gridlines & Y labels
    for i in range(5):
        val = int(y_max * i / 4)
        y = sy(val)
        parts.append(
            f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width - pad_r}" y2="{y:.1f}" '
            f'stroke="#334155" stroke-width="1" stroke-dasharray="3,4"/>'
        )
        parts.append(
            f'<text x="{pad_l - 10}" y="{y + 4:.1f}" text-anchor="end" fill="#94a3b8" font-size="11">{val:,}</text>'
        )

    # Vertical gridlines & X labels
    x_ticks = 6
    for i in range(x_ticks + 1):
        yr = int(round(max_year * i / x_ticks))
        x = sx(yr)
        parts.append(
            f'<line x1="{x:.1f}" y1="{pad_t}" x2="{x:.1f}" y2="{pad_t + plot_h}" '
            f'stroke="#1e293b" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{x:.1f}" y="{height - 16}" text-anchor="middle" fill="#94a3b8" font-size="11">Yr {yr:,}</text>'
        )

    # Downsample SVG polyline if needed (>400 points) for crisp rendering
    step = max(1, len(snapshots) // 400)
    sampled = snapshots[::step]
    if sampled[-1]["year"] != snapshots[-1]["year"]:
        sampled.append(snapshots[-1])

    pts = [f"{sx(s['year']):.1f},{sy(s['total_population']):.1f}" for s in sampled]
    area_pts = [f"{sx(sampled[0]['year']):.1f},{pad_t + plot_h:.1f}"] + pts + [
        f"{sx(sampled[-1]['year']):.1f},{pad_t + plot_h:.1f}"
    ]
    parts.append(f'<polygon points="{" ".join(area_pts)}" fill="url(#popGrad)"/>')
    parts.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="#38bdf8" stroke-width="2.2"/>')

    # Turning-point vertical markers (Dragonbond Forged / Lost / Extinction)
    for ev in turning_events:
        x = sx(ev["year"])
        color = "#f59e0b" if ev["event_type"] == "DRAGONBOND_FORGED" else "#ef4444"
        label = html.escape(f"Year {ev['year']}: {ev['event_type']} — {ev['summary']}")
        parts.append(
            f'<line x1="{x:.1f}" y1="{pad_t}" x2="{x:.1f}" y2="{pad_t + plot_h}" '
            f'stroke="{color}" stroke-width="1.3" stroke-dasharray="4,3" opacity="0.85">'
            f'<title>{label}</title></line>'
        )
        parts.append(
            f'<circle cx="{x:.1f}" cy="{pad_t + 6}" r="4" fill="{color}">'
            f'<title>{label}</title></circle>'
        )

    # Axes border
    parts.append(
        f'<line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t + plot_h}" stroke="#475569" stroke-width="1.2"/>'
    )
    parts.append(
        f'<line x1="{pad_l}" y1="{pad_t + plot_h}" x2="{width - pad_r}" y2="{pad_t + plot_h}" stroke="#475569" stroke-width="1.2"/>'
    )
    parts.append(
        f'<text x="18" y="{pad_t + plot_h / 2:.1f}" transform="rotate(-90 18 {pad_t + plot_h / 2:.1f})" '
        f'text-anchor="middle" fill="#cbd5e1" font-size="11">Total Population</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts)


def _build_map_svg(
    regions: list[dict[str, Any]],
    settlements: list[dict[str, Any]],
    meta: dict[str, Any],
    width: int = 620,
    height: int = 500,
) -> str:
    pad = 36
    map_w = width - 2 * pad
    map_h = height - 2 * pad
    biome_grid = meta.get("biome_grid")
    grid_w = float(meta.get("map_width", biome_grid["width"] if biome_grid else 100))
    grid_h = float(meta.get("map_height", biome_grid["height"] if biome_grid else 100))
    corridor_x = float(meta.get("danger_corridor_x", grid_w * 0.56))
    bonded_houses = set(meta.get("dragonbond_houses", []))

    def mx(x: float) -> float:
        return pad + (x / max(1.0, grid_w)) * map_w

    def my(y: float) -> float:
        return pad + (y / max(1.0, grid_h)) * map_h

    cx_line = mx(corridor_x)
    parts: list[str] = [
        f'<svg viewBox="0 0 {width} {height}" class="map-svg" role="img" aria-label="2D Continent Map">',
        f'<rect x="{pad}" y="{pad}" width="{map_w}" height="{map_h}" rx="8" fill="#0b1120" stroke="#334155" stroke-width="1.5"/>',
    ]

    # Render compact run-length-encoded SVG terrain tiles from Year-0 60x60 biome_grid
    if biome_grid and biome_grid.get("rows"):
        rows = biome_grid["rows"]
        cw = map_w / max(1.0, grid_w)
        ch = map_h / max(1.0, grid_h)
        for ry_i, row_str in enumerate(rows):
            x_i = 0
            n_cols = len(row_str)
            while x_i < n_cols:
                ch_code = row_str[x_i]
                run_end = x_i + 1
                while run_end < n_cols and row_str[run_end] == ch_code:
                    run_end += 1
                if ch_code != "~":
                    fill = TERRAIN_CHAR_FILL.get(ch_code, "#1c2822")
                    parts.append(
                        f'<rect x="{pad + x_i * cw:.1f}" y="{pad + ry_i * ch:.1f}" '
                        f'width="{(run_end - x_i) * cw + 0.4:.1f}" height="{ch + 0.4:.1f}" fill="{fill}"/>'
                    )
                x_i = run_end
    else:
        parts.append(
            f'<rect x="{pad}" y="{pad}" width="{cx_line - pad:.1f}" height="{map_h}" rx="10" fill="#132235" opacity="0.75"/>'
        )

    parts.extend([
        f'<rect x="{cx_line:.1f}" y="{pad}" width="{pad + map_w - cx_line:.1f}" height="{map_h}" fill="#7f1d1d" fill-opacity="0.18"/>',
        f'<line x1="{cx_line:.1f}" y1="{pad}" x2="{cx_line:.1f}" y2="{pad + map_h}" stroke="#ef4444" stroke-width="1.6" stroke-dasharray="6,4"/>',
        f'<text x="{pad + 10}" y="{pad + 18}" fill="#7dd3fc" font-size="11" font-weight="600">WESTERN FRONTIER</text>',
        f'<text x="{cx_line + 10:.1f}" y="{pad + 18}" fill="#fca5a5" font-size="11" font-weight="600">DRAGON CORRIDOR</text>',
    ])

    # Subtle 20-unit grid
    for g in (20, 40, 60, 80):
        gx, gy = mx(g), my(g)
        parts.append(f'<line x1="{gx:.1f}" y1="{pad}" x2="{gx:.1f}" y2="{pad + map_h}" stroke="#1e293b" stroke-width="1"/>')
        parts.append(f'<line x1="{pad}" y1="{gy:.1f}" x2="{pad + map_w}" y2="{gy:.1f}" stroke="#1e293b" stroke-width="1"/>')

    # 1. Plot regions (undiscovered / unsettled biome sites)
    for r in regions:
        rx, ry = mx(r["x"]), my(r["y"])
        color = BIOME_COLORS.get(r["biome"], "#94a3b8")
        opacity = "0.75" if r["discovered"] else "0.28"
        tip = html.escape(
            f"{r['name']} ({r['biome']}) | Danger: {'Yes' if r['is_danger_zone'] else 'No'} | "
            f"Fertility: {r['fertility']} | Relics: {r['relic_richness']} | "
            f"Status: {'Discovered' if r['discovered'] else 'Uncharted'}"
        )
        parts.append(
            f'<circle cx="{rx:.1f}" cy="{ry:.1f}" r="4.5" fill="{color}" fill-opacity="{opacity}" '
            f'stroke="#0f172a" stroke-width="1"><title>{tip}</title></circle>'
        )

    # 2. Plot historical destroyed/razed settlements as subtle X markers
    for s in settlements:
        if s["alive"]:
            continue
        sx_, sy_ = mx(s["x"]), my(s["y"])
        tip = html.escape(
            f"RUINS of {s['name']} ({s['biome']}) | Founded Yr {s['founded_year']}, Destroyed Yr {s['destroyed_year']}"
        )
        parts.append(
            f'<g opacity="0.65"><title>{tip}</title>'
            f'<line x1="{sx_-4:.1f}" y1="{sy_-4:.1f}" x2="{sx_+4:.1f}" y2="{sy_+4:.1f}" stroke="#fb7185" stroke-width="1.6"/>'
            f'<line x1="{sx_+4:.1f}" y1="{sy_-4:.1f}" x2="{sx_-4:.1f}" y2="{sy_+4:.1f}" stroke="#fb7185" stroke-width="1.6"/>'
            f'</g>'
        )

    # 3. Plot living settlements sized by population
    living = [s for s in settlements if s["alive"]]
    max_pop = max([s["population"] for s in living] or [100])
    for s in living:
        sx_, sy_ = mx(s["x"]), my(s["y"])
        radius = 6.0 + 11.0 * math.sqrt(s["population"] / max(max_pop, 1))
        color = BIOME_COLORS.get(s["biome"], "#38bdf8")
        shielded = (s.get("ruler_house") in bonded_houses)
        tip = html.escape(
            f"{s['name']} ({s['biome']}) | Pop: {s['population']:,} | Tech: {s['tech_level']:.2f} | "
            f"Ruler: {s.get('ruler_name') or 'None'} of House {s.get('ruler_house') or 'None'} | "
            f"Fort: {s['fortification']:.2f}" + (" | DRAGONBOND SHIELDED" if shielded else "")
        )
        if shielded:
            parts.append(
                f'<circle cx="{sx_:.1f}" cy="{sy_:.1f}" r="{radius + 4.5:.1f}" fill="none" '
                f'stroke="#fbbf24" stroke-width="2.2" stroke-dasharray="3,2"/>'
            )
        parts.append(
            f'<circle cx="{sx_:.1f}" cy="{sy_:.1f}" r="{radius:.1f}" fill="{color}" fill-opacity="0.90" '
            f'stroke="#f8fafc" stroke-width="1.5"><title>{tip}</title></circle>'
        )
        label_y = sy_ - radius - 4
        if label_y < pad + 28:
            label_y = sy_ + radius + 12
        parts.append(
            f'<text x="{sx_:.1f}" y="{label_y:.1f}" text-anchor="middle" fill="#e2e8f0" '
            f'font-size="10" font-weight="600">{html.escape(s["name"])}</text>'
        )

    parts.append("</svg>")
    return "\n".join(parts)


def render_html_report(db_path: Path, out_html: Path) -> Path:
    meta = load_run_meta(db_path)
    snapshots = load_snapshots(db_path)
    regions, settlements = load_map_data(db_path)
    major_events = load_events(db_path, min_impact=8, limit=60)
    turning_events = [
        e for e in load_events(db_path, min_impact=9)
        if e["event_type"] in ("DRAGONBOND_FORGED", "DRAGONBOND_LOST", "CONTINENT_EXTINCTION")
    ]

    pop_svg = _build_population_svg(snapshots, turning_events)
    map_svg = _build_map_svg(regions, settlements, meta)

    event_rows = "\n".join(
        f"<tr><td>{e['year']:,}</td><td><span class='badge b-{e['impact_score']}'>{e['impact_score']}</span></td>"
        f"<td><code>{html.escape(e['event_type'])}</code></td><td>{html.escape(e['summary'])}</td></tr>"
        for e in major_events
    )

    legend_items = "".join(
        f"<span class='legend-item'><i style='background:{col}'></i>{html.escape(name)}</span>"
        for name, col in BIOME_COLORS.items()
    )

    outcome_cls = "ok" if meta.get("outcome") == "SURVIVED" else "dead"
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>SimWorld History Report — Seed {meta.get('seed')}</title>
<style>
  :root {{
    --bg: #0b1120; --card: #111827; --border: #1f2937;
    --text: #e2e8f0; --muted: #94a3b8; --accent: #38bdf8;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 28px; background: var(--bg); color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    line-height: 1.5;
  }}
  .wrap {{ max-width: 1180px; margin: 0 auto; }}
  header {{ display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 12px; margin-bottom: 20px; }}
  h1 {{ margin: 0; font-size: 1.65rem; letter-spacing: -0.02em; }}
  .pill {{ padding: 4px 12px; border-radius: 999px; font-size: 0.8rem; font-weight: 700; }}
  .pill.ok {{ background: #064e3b; color: #6ee7b7; }}
  .pill.dead {{ background: #7f1d1d; color: #fca5a5; }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(155px, 1fr)); gap: 12px; margin-bottom: 22px; }}
  .kpi {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }}
  .kpi .lbl {{ font-size: 0.76rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }}
  .kpi .val {{ font-size: 1.35rem; font-weight: 700; margin-top: 4px; }}
  .panel {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 18px 20px; margin-bottom: 20px; }}
  .panel h2 {{ margin: 0 0 6px; font-size: 1.1rem; }}
  .sub {{ margin: 0 0 14px; font-size: 0.86rem; color: var(--muted); }}
  .chart-svg, .map-svg {{ width: 100%; height: auto; display: block; }}
  .map-grid {{ display: grid; grid-template-columns: 1.65fr 1fr; gap: 18px; align-items: start; }}
  @media (max-width: 860px) {{ .map-grid {{ grid-template-columns: 1fr; }} }}
  .legend {{ display: flex; flex-wrap: wrap; gap: 10px 14px; margin-top: 10px; font-size: 0.82rem; color: var(--muted); }}
  .legend-item {{ display: inline-flex; align-items: center; gap: 6px; }}
  .legend-item i {{ width: 10px; height: 10px; border-radius: 50%; display: inline-block; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.88rem; }}
  th, td {{ padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; vertical-align: top; }}
  th {{ color: var(--muted); font-weight: 600; font-size: 0.78rem; text-transform: uppercase; }}
  .badge {{ display: inline-block; min-width: 24px; text-align: center; border-radius: 6px; padding: 2px 6px; font-weight: 700; font-size: 0.78rem; background: #1e293b; color: #f8fafc; }}
  .b-10 {{ background: #b45309; color: #fef3c7; }}
  .b-9 {{ background: #991b1b; color: #fee2e2; }}
  .b-8 {{ background: #1d4ed8; color: #dbeafe; }}
  code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.8rem; color: #93c5fd; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>Dragon Continent History — Seed {meta.get('seed')}</h1>
    <span class="pill {outcome_cls}">{meta.get('outcome')} • {meta.get('years_simulated', 0):,} Years</span>
  </header>

  <section class="kpis">
    <div class="kpi"><div class="lbl">Final Population</div><div class="val">{meta.get('final_population', 0):,}</div></div>
    <div class="kpi"><div class="lbl">Peak Population</div><div class="val">{meta.get('peak_population', 0):,}</div></div>
    <div class="kpi"><div class="lbl">Active / Founded</div><div class="val">{meta.get('active_settlements', 0)} / {meta.get('total_settlements_founded', 0)}</div></div>
    <div class="kpi"><div class="lbl">Settlements Razed</div><div class="val">{meta.get('settlements_razed', 0)}</div></div>
    <div class="kpi"><div class="lbl">Dragonbonds (F / L)</div><div class="val">{meta.get('dragonbond_forged', 0)} / {meta.get('dragonbond_lost', 0)}</div></div>
    <div class="kpi"><div class="lbl">Avg Arcane Tech</div><div class="val">{meta.get('avg_tech_level', 0):.2f}</div></div>
  </section>

  <section class="panel">
    <h2>Continent Population &amp; Dragonbond Eras</h2>
    <p class="sub">Blue curve tracks aggregate population; shaded amber bands mark eras with an active Dragonbound House; dashed vertical lines mark Dragonbond forged (amber) or lost (crimson).</p>
    {pop_svg}
  </section>

  <section class="panel">
    <h2>2D Fantasy Continent Map</h2>
    <p class="sub">Hover any region, city, or ruin for telemetry. Golden dashed halos indicate settlements shielded by an active Dragonbound dynasty; red crosses mark razed ruins.</p>
    <div class="map-grid">
      <div>{map_svg}</div>
      <div>
        <h3 style="margin-top:0;font-size:0.95rem;">Biome &amp; Symbol Legend</h3>
        <div class="legend">{legend_items}</div>
        <ul style="font-size:0.85rem;color:#cbd5e1;padding-left:18px;margin-top:14px;">
          <li><strong>Circle size</strong>: Active settlement population</li>
          <li><strong>Golden dashed halo</strong>: Dragonbond-shielded city</li>
          <li><strong>Red &times; marker</strong>: Razed or abandoned settlement</li>
          <li><strong>Small faint dot</strong>: Unsettled / uncharted biome site</li>
          <li><strong>Red shaded half (x &ge; {meta.get('danger_corridor_x', 52):.0f})</strong>: 60-year Dragon Migration Corridor</li>
        </ul>
        <p style="font-size:0.84rem;color:#94a3b8;">
          <strong>Active Dragonbond Houses:</strong> {html.escape(', '.join(meta.get('dragonbond_houses', [])) or 'None')}<br/>
          <strong>Historically Bonded Houses:</strong> {html.escape(', '.join(meta.get('ever_bonded_houses', [])) or 'None')}
        </p>
      </div>
    </div>
  </section>

  <section class="panel">
    <h2>Major Historical Turning Points (Impact &ge; 8)</h2>
    <p class="sub">Showing up to 60 defining moments extracted from SQLite event logs.</p>
    <table>
      <thead><tr><th>Year</th><th>Impact</th><th>Event</th><th>Summary</th></tr></thead>
      <tbody>{event_rows or '<tr><td colspan="4">No events with impact &ge; 8 recorded.</td></tr>'}</tbody>
    </table>
  </section>
</div>
</body>
</html>
"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(doc, encoding="utf-8")
    return out_html


def render_pngs_matplotlib(db_path: Path, out_dir: Path) -> tuple[Path, Path] | None:
    try:
        import matplotlib.pyplot as plt  # type: ignore[import-not-found]
    except ImportError:
        print(
            "Note: matplotlib is not installed, skipping --png export. "
            "Install it (`pip install matplotlib`) to generate static PNGs."
        )
        return None

    meta = load_run_meta(db_path)
    snapshots = load_snapshots(db_path)
    regions, settlements = load_map_data(db_path)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Population chart PNG
    years = [s["year"] for s in snapshots]
    pops = [s["total_population"] for s in snapshots]
    fig, ax = plt.subplots(figsize=(10, 4.5), dpi=140)
    ax.plot(years, pops, color="#0284c7", linewidth=2)
    ax.fill_between(years, pops, alpha=0.18, color="#38bdf8")
    ax.set_title(f"Dragon Continent Population (Seed {meta.get('seed')}, {meta.get('outcome')})")
    ax.set_xlabel("Year")
    ax.set_ylabel("Total Population")
    ax.grid(True, linestyle="--", alpha=0.35)
    pop_png = out_dir / f"{db_path.stem}_population.png"
    fig.tight_layout()
    fig.savefig(pop_png)
    plt.close(fig)

    # 2. 2D Continent Map PNG
    fig, ax = plt.subplots(figsize=(7.5, 6), dpi=140)
    corridor_x = float(meta.get("danger_corridor_x", 52.0))
    ax.axvspan(corridor_x, 100, color="#ef4444", alpha=0.14, label="Dragon Migration Corridor")
    ax.axvline(corridor_x, color="#dc2626", linestyle="--", linewidth=1.2)
    for r in regions:
        ax.scatter(r["x"], r["y"], s=28, color=BIOME_COLORS.get(r["biome"], "#64748b"), alpha=0.45)
    for s in settlements:
        if s["alive"]:
            ax.scatter(
                s["x"],
                s["y"],
                s=max(45, s["population"] ** 0.55),
                color=BIOME_COLORS.get(s["biome"], "#0284c7"),
                edgecolors="black",
                linewidths=1.0,
            )
            ax.annotate(s["name"], (s["x"], s["y"]), xytext=(4, 4), textcoords="offset points", fontsize=8)
        else:
            ax.scatter(s["x"], s["y"], marker="x", s=40, color="#e11d48", alpha=0.7)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.invert_yaxis()
    ax.set_title(f"2D Continent Map — Seed {meta.get('seed')} (Year {meta.get('years_simulated')})")
    ax.set_xlabel("West -> East (x)")
    ax.set_ylabel("North -> South (y)")
    map_png = out_dir / f"{db_path.stem}_map.png"
    fig.tight_layout()
    fig.savefig(map_png)
    plt.close(fig)

    return pop_png, map_png


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Visualize SimWorld SQLite logs into HTML+SVG (and optional PNG).")
    parser.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    parser.add_argument("--out", type=str, default=None, help="Output HTML path (default: <db_stem>_report.html)")
    parser.add_argument("--png", action="store_true", help="Also export static PNG charts if matplotlib is installed")
    args = parser.parse_args(argv)

    db_path = Path(args.db)
    if not db_path.exists():
        print(f"Error: database not found: {db_path}", file=sys.stderr)
        return 1

    out_html = Path(args.out) if args.out else db_path.with_name(f"{db_path.stem}_report.html")
    written = render_html_report(db_path, out_html)
    print(f"Generated interactive HTML+SVG report: {written}")

    if args.png:
        pngs = render_pngs_matplotlib(db_path, out_html.parent)
        if pngs:
            print(f"Generated PNG charts: {pngs[0]}, {pngs[1]}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
