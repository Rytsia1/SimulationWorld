# SimWorld — Autonomous Fantasy History Simulator

A headless, deterministic, tick-based autonomous history simulator written in pure Python (zero required third-party dependencies). Designed to simulate **10,000 years** of emergent fantasy civilization history in **under 1 second** per run.

## World Premise & Core Rules

- **Setting:** 100 shipwreck survivors land on the western shore (`Wreckfall Haven`) of an uncharted 100×100 fantasy continent split across 5 biomes: `Safe Coast`, `Ancient Forest`, `Mystic Highlands`, `Sunken Ruins`, and `Dragon Peaks`.
- **Core Rule 1 (Periodic Threat):** Every **60 years**, the **Great Dragon Migration** sweeps the eastern Ash Corridor (`is_danger_zone = True`), burning or razing unprotected settlements. Every **210 years**, an **Ash Winter Blight** tests food stockpiles continent-wide.
- **Core Rule 2 (Turning Point Mechanic):** Bold, cunning rulers in danger zones can risk their lives attempting to forge a rare, **dynasty-exclusive Dragonbond**. While a Dragonbound `house` survives and rules, it shields its settlements from Dragon Migrations and projects overwhelming military power. If that bloodline goes extinct, the Dragonbond dies with it.
- **Early Extinction:** If every settlement perishes before year 10,000, the run halts early and records `EXTINCTION` for multi-seed survival analytics.

## Project Structure

```
SimulationWorld/
├── pyproject.toml
├── README.md
├── src/simworld/
│   ├── models.py        # World, Settlement, Character, EventLog, Region, GlobalThreat, YearlySnapshot
│   ├── worldgen.py      # Deterministic fantasy continent, biome layout, and dynasty generator
│   ├── ai.py            # Trait-based Utility Scoring engine for ruler decisions
│   ├── engine.py        # Headless 4-phase yearly tick pipeline
│   ├── storage.py       # SQLite primary storage + automatic events.jsonl export
│   ├── extractor.py     # Story Extractor: high-impact chronicle, dynasty lineage tree, batch runner
│   └── cli.py           # CLI commands (`run`, `chronicle`, `lineage`, `batch`)
├── scripts/
│   └── visualize.py     # Zero-dependency HTML+SVG report generator (+ optional `--png` via matplotlib)
├── tests/
│   └── test_simulation.py
├── web/                 # Interactive React + TypeScript + Tailwind + HTML5 Canvas Visualizer
│   ├── public/          # sql-wasm.wasm for in-browser SQLite (.db) decoding
│   └── src/
│       ├── data/        # types, timelineIndex, mockGenerator (1,000y), sqlLoader, jsonLoader
│       └── components/  # WorldMapCanvas, PopulationChart, TimelineScrubber, ChroniclePanel, Inspector, ImportModal
└── output/              # Generated `.db`, `_events.jsonl`, `_web.json`, and `_report.html` artifacts
```

## Quick Start (Python Simulator)

Set `PYTHONPATH=src` (or run `pip install -e .`):

```powershell
$env:PYTHONPATH = "src"

# 1. Run a 10,000-year deterministic simulation (writes SQLite .db + events.jsonl + optional web JSON)
python -m simworld run --seed 42 --years 10000 --out output/sim_seed42_10000y.db --web-json

# 2. Extract major historical chronicle (impact_score >= 7) for the first 1,000 years
python -m simworld chronicle output/sim_seed42_10000y.db --min-impact 7 --max-year 1000

# 3. List notable dynasties & trace a bloodline from founding to extinction/present
python -m simworld lineage output/sim_seed42_10000y.db --list-houses
python -m simworld lineage output/sim_seed42_10000y.db

# 4. Run a 20-seed comparative batch benchmark (20 x 10,000 years)
python -m simworld batch --seeds 20 --years 10000

# 5. Generate static zero-dependency HTML+SVG report (add --png if matplotlib is installed)
python scripts/visualize.py output/sim_seed42_10000y.db
```

## Interactive Web History Visualizer (`web/`)

Run the React + TypeScript + HTML5 Canvas visualizer:

```powershell
cd web
npm install
npm run dev
```

Open the local URL printed by Vite (default `http://localhost:5173`).

### Importing Real 10,000-Year Simulation Files
- On startup, the visualizer loads a **built-in 1,000-year mock world** so you can scrub, zoom, filter lineages, and test Cinema Mode immediately.
- To load real simulation output, click **Import .db / .json** (or drag and drop directly onto the window) and select:
  - `output/sim_seed42_10000y.db` — decoded directly in the browser via `sql.js` WebAssembly (no backend server required).
  - `output/sim_seed42_10000y_web.json` — unified JSON bundle emitted with `--web-json`.
  - `output/sim_seed42_10000y_events.jsonl` — line-delimited EventLog stream.

### Keyboard Shortcuts
- `Space`: Play / Pause timeline
- `[` / `]`: Jump to Previous / Next Major Event (`impact_score >= 8`)
- `C`: Toggle **Cinema Mode** (clean full-screen map HUD for video recording)
- `Esc`: Close modal, inspector, or exit Cinema Mode

## Running Tests

```powershell
python -m unittest discover -s tests -v
```
