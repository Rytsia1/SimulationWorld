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
│   ├── engine.py        # Headless deterministic yearly tick pipeline (step_year / run / export_state)
│   ├── runtime.py       # SimulationRunner: fixed-cadence background loop, lifecycle & throughput telemetry
│   ├── updates.py       # Sequenced WorldUpdate (full snapshot keyframes vs. compact deltas) & UpdateBuffer
│   ├── worker.py        # Per-session multiprocessing.Process worker isolating CPU ticks from API
│   ├── sessions.py      # Async SessionManager bridging workers, UpdateBuffer & WebSocket subscribers
│   ├── persistence.py   # SQLite SessionStore, lossless typed JSON+zlib checkpoints, restore & resume
│   ├── api.py           # Optional FastAPI REST + WebSocket live backend server (`pip install -e ".[api]"`)
│   ├── storage.py       # SQLite primary storage + automatic events.jsonl & _web.json export
│   ├── extractor.py     # Story Extractor: high-impact chronicle, dynasty lineage tree, batch runner
│   └── cli.py           # CLI commands (`run`, `chronicle`, `lineage`, `batch`)
├── scripts/
│   ├── visualize.py     # Zero-dependency HTML+SVG report generator (+ optional `--png` via matplotlib)
│   └── benchmark_live.py # Sustained engine throughput, delta compression & 2,000y memory benchmark
├── tests/
│   ├── test_simulation.py
│   ├── test_interactions.py
│   ├── test_engine_stepping.py
│   ├── test_runtime.py
│   ├── test_updates.py
│   ├── test_api.py
│   ├── test_persistence.py
│   └── test_stability_qa.py
├── docs/
│   └── ARCHITECTURE_TIME_MODEL.md
├── web/                 # Interactive React + TypeScript + Tailwind + HTML5 Canvas Visualizer
│   ├── public/          # sql-wasm.wasm for in-browser SQLite (.db) decoding
│   └── src/
│       ├── data/        # types, timelineIndex, updateBuffer, mockGenerator, sqlLoader, jsonLoader
│       ├── live/        # wsClient (REST+WS), worldStateManager, animationState (5-state buffer & throughput)
│       ├── hooks/       # useLiveSimulation, useAnimationController
│       └── components/  # WorldMapCanvas, PopulationChart, TimelineScrubber, ChroniclePanel, SettlementInspector, LiveControlBar, ImportModal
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

## Live Simulation Architecture

SimWorld strictly separates **backend simulation time** (`simulationYear`) from **frontend animation time** (`displayYear`):

- **1 Tick = 1 Year** on a fixed backend cadence (default `20 ticks/sec`, configurable per session, never altered by frontend animation speed).
- **Worker Process Isolation**: Each live session runs `SimulationRunner` inside its own dedicated `multiprocessing.Process` (`src/simworld/worker.py`) so CPU-bound ticks never block FastAPI's `asyncio` event loop.
- **Full Snapshots + Compact Deltas**: `WorldUpdateBuilder` assigns strictly monotonic sequence IDs (`seq = 1, 2, 3...`), emitting full `WorldSnapshot` keyframes every 10 years (plus Year 1, migrations, and extinction) and compact `WorldDelta` patches carrying **100% of yearly events** on intermediate years.
- **Batched WebSocket & Bounded Buffers**: Catch-up and burst ticks are delivered via `update_batch` frames into `WorldUpdateBuffer` (`web/src/data/updateBuffer.ts`) with duplicate suppression, gap detection, keyframe resync, and anchor-safe retention. When `displayYear` reaches `simulationYear`, the frontend waits at the live edge and **never fabricates** future years.

See [docs/ARCHITECTURE_TIME_MODEL.md](docs/ARCHITECTURE_TIME_MODEL.md) for the complete specification.

### Running the Live Backend (FastAPI + WebSocket)

Core `simworld` stays pure Python (`dependencies = []`). Install the optional `api` extra to run the live server:

```powershell
pip install -e ".[api]"
$env:PYTHONPATH = "src"
$env:SIMWORLD_DB_PATH = "output/live_sessions.db"
python -m uvicorn simworld.api:app --host 127.0.0.1 --port 8000
```

**REST & WebSocket Endpoints** (intentionally no animation-speed endpoint):

| Endpoint | Purpose |
| :--- | :--- |
| `POST /simulations` | Create a new isolated simulation session in its own worker process |
| `GET /simulations` / `GET /simulations/{id}` | Inspect active sessions, `worker_pid`, status & throughput telemetry |
| `POST /simulations/{id}/pause` | Pause backend simulation engine (stops generating new years) |
| `POST /simulations/{id}/resume` | Resume backend simulation engine |
| `POST /simulations/{id}/step` | Manually advance backend engine by exactly 1 year (requires paused state) |
| `POST /simulations/{id}/checkpoint` | Persist a lossless SQLite checkpoint immediately |
| `GET /simulations/{id}/checkpoints` | List saved checkpoints for a session |
| `POST /simulations/{id}/restore` | Restore & resume a persisted session (works across server restarts) |
| `DELETE /simulations/{id}` | Stop worker process and delete session |
| `WS /ws/simulations/{id}?last_seq=N` | Stream `init`, `update` / `update_batch`, `status`, `resync`, and `error` messages |

### Running the Frontend Visualizer (`web/`)

```powershell
cd web
npm install
npm run dev
```

Open `http://localhost:5173` (default API URL `http://127.0.0.1:8000`, overridable via `VITE_API_BASE_URL` or the **Live Server** bar).

1. Click **Live Server** in the header bar.
2. Choose a **Seed** and fixed backend **Cadence** (`5`, `10`, or `20 tps`) and click **New Live World**.
3. If your browser disconnects or refreshes, the backend session keeps running; re-attaching with `?last_seq=N` catches up missed updates or resyncs from a keyframe automatically.

### Save / Load & Crash Recovery

When `SIMWORLD_DB_PATH` is set, `SessionStore` (`src/simworld/persistence.py`) stores session metadata and rolling checkpoints (`checkpoint_interval=50`, `max_checkpoints=10`, plus automatic checkpoints on `pause`, `stop`, and completion). Each checkpoint serializes the full world, `WorldMap`, exact `rng.getstate()`, cooldowns, counters, character/house indexes, and `CausalityTracker` using a safe `zlib`-compressed typed JSON codec — guaranteeing bit-exact deterministic continuation without replaying Year 1..N.

### Animation Controls (Frontend vs. Simulation)

- **Simulation Controls** (`LiveControlBar`): **Pause Simulation**, **Resume Simulation**, and **Step Year** govern the backend worker process only.
- **Animation Controls** (`TimelineScrubber`):
  - **Pause Animation / Resume Animation**: Pauses or resumes visual playback without stopping the backend engine.
  - **Anim Speed (`1× | 2× | 4× | 8× | 16× | 20×`)**: Controls `useAnimationController` (`displayYear`) only.
  - **Follow Live & Live Edge Indicator**: Scrub backwards freely to inspect historical years (Settlement Inspector & Chronicle strictly reflect `displayYear`), then click **Follow Live** to snap back to the live edge.
  - **5-State Buffer Status**: Displays `Playing`, `Paused`, `Catching up`, `Waiting for new data`, or `Disconnected`.
  - **Throughput Meter**: Measures backend `Engine (y/s)` and frontend `Anim (y/s)` independently, surfacing a **Throughput-Limited** badge whenever selected animation speed exceeds backend engine throughput.

### Historical Replay (Offline `.db` / `.json` / `.jsonl`)
- On startup, the visualizer loads a **built-in 1,000-year mock world** so you can scrub, zoom, filter lineages, and test Cinema Mode immediately without running a backend.
- To load real simulation output offline, click **Import .db / .json** (or drag and drop directly onto the window) and select:
  - `output/sim_seed42_10000y.db` — decoded directly in the browser via `sql.js` WebAssembly (full parity with Web JSON, no backend server required).
  - `output/sim_seed42_10000y_web.json` — unified JSON bundle emitted with `--web-json`.
  - `output/sim_seed42_10000y_events.jsonl` — line-delimited EventLog stream.

### Keyboard Shortcuts
- `Space`: Pause / Resume Animation
- `[` / `]`: Jump to Previous / Next Major Event (`impact_score >= 8`)
- `C`: Toggle **Cinema Mode** (clean full-screen map HUD for video recording)
- `Esc`: Close modal, inspector, or exit Cinema Mode

## Running Tests & Benchmarks

```powershell
$env:PYTHONPATH = "src"

# Run full unit, interaction, determinism, runtime, API, persistence & QA test suite
python -m unittest discover -s tests -v

# Benchmark sustained engine throughput, delta compression & 2,000-year memory stability
python scripts/benchmark_live.py --years 2000 --seed 42
```
