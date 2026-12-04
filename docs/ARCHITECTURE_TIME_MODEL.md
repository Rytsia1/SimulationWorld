# SimWorld Time & State Architecture Model

This document defines the foundational rules separating **backend simulation time** from **frontend animation time** across SimWorld. All future streaming, buffering, and playback features must adhere to these invariants.

---

## Core Rules

| Component | Rule |
| :--- | :--- |
| **Simulation tick** | `1 tick = 1 year` |
| **Simulation cadence** | Fixed and backend-controlled; never sped up, slowed down, or driven by frontend playback controls |
| **Animation speed** | Frontend-only playback speed over buffered data: `1×`, `2×`, `4×`, `8×`, `16×`, `20×` |
| **World state** | Backend (`SimulationEngine`) is the single source of truth |
| **Animation state** | Frontend controls `displayYear` independently of backend `simulationYear` |
| **Data buffer** | Stores backend ticks not yet rendered by the frontend |

---

## Dual Time Variables

The system strictly separates two time cursors:

```ts
// Latest year processed by the backend SimulationEngine
const simulationYear = 1250;

// Year currently rendered by the frontend visualizer
const displayYear = 1240;
```

### Catch-Up & Wait-at-Head Invariant

1. When `displayYear < simulationYear`, the frontend may advance `displayYear` at any user-selected animation speed (`1×`, `2×`, `4×`, `8×`, `16×`, `20×`) to catch up through the buffered ticks.
2. When `displayYear >= simulationYear`, the frontend **must clamp** `displayYear = simulationYear` and wait for the next backend tick.
3. The frontend **must never** extrapolate, invent, or simulate fictional future years or world mutations beyond `simulationYear`.

---

## Dataflow Architecture

```mermaid
sequenceDiagram
    participant Engine as Backend SimulationEngine (Fixed Cadence)
    participant Buffer as Frontend Data Buffer
    participant View as Frontend Visualizer (1x..20x)

    loop Fixed Backend Cadence (1 tick = 1 year)
        Engine->>Engine: step_year(capture_snapshot=True)
        Engine-->>Buffer: Emit TickResult (year = simulationYear)
    end

    loop requestAnimationFrame (displayYear)
        alt displayYear < simulationYear
            View->>Buffer: Sample buffered state at displayYear
            View->>View: Advance displayYear += dt * animationSpeed
        else displayYear >= simulationYear
            View->>View: Clamp displayYear = simulationYear (wait for backend)
        end
    end
```

---

## Backend Engine Contract (`SimulationEngine`)

To support both batch execution (`run()`) and live fixed-cadence stepping (`step_year()`), `src/simworld/engine.py` exposes:

- `engine.initialize() -> None`: Idempotent Year-1 bootstrap (emits `HUMAN_ARRIVAL` and records the initial Year-1 snapshot). Called automatically on the first `step_year()` if not invoked explicitly.
- `engine.step_year(capture_snapshot: bool | None = None) -> TickResult`: Advances the simulation by **exactly 1 year** (`1 tick = 1 year`), returning a lightweight `TickResult`:
  - `year: int` — the `simulationYear` just processed.
  - `events: list[EventLog]` — events emitted during this tick.
  - `snapshot: YearlySnapshot | None` — yearly snapshot captured on this tick (always populated when `capture_snapshot=True` or `config.snapshot_interval == 1`).
  - `settlement_snapshots: list[SettlementSnapshot]` — per-settlement states captured on this tick.
  - `migration_year: bool` — whether a continent migration wave occurred this year.
  - `extinct: bool` — whether continent extinction was reached.
  - `total_population: int` — living continent population after the tick.
  - `active_settlements: int` — count of living settlements after the tick.
- `engine.run() -> SimulationResult`: Batch entrypoint that calls `initialize()`, loops `step_year()` up to `config.years` (stopping on `tick.extinct`), and returns `finalize()`.
- `engine.finalize(elapsed_seconds: float = 0.0) -> SimulationResult`: Assembles aggregate stats and a `SimulationResult` compatible with `save_simulation()` and `export_web_json()`.

### Determinism Guarantee

For any fixed `SimulationConfig(seed, years, ...)`, running `engine.run()` must produce the exact same world state, RNG internal state, event log, snapshots, factions, settlements, and characters as calling `engine.step_year()` `years` times (stopping on `tick.extinct`) followed by `engine.finalize()`.

---

## Continuous Runtime Contract (`SimulationRunner`)

`src/simworld/runtime.py` wraps `SimulationEngine` in a thread-safe background runtime (`SimulationRunner`) that enforces the fixed backend cadence:

- **Fixed Cadence**: `RunnerConfig.target_ticks_per_sec` defaults to `20.0` (`50 ms` per yearly tick) and is immutable for the lifetime of the runner. Frontend animation speed changes (`1×..20×`) never modify the runner's schedule.
- **Anti-Spiral-of-Death**: If a single tick exceeds `tick_interval_sec`, `overrun_ticks` increments, `cadence_lagging` flips to `True`, and the next deadline re-anchors to `now` rather than bursting multiple ticks back-to-back.
- **Lifecycle**: `start()`, `pause()`, `resume()`, `stop()`, `reset(seed=None)`, and synchronous `step_once()` (permitted when `IDLE`, `PAUSED`, or `STOPPED` for deterministic debugging).
- **Bounded Buffer & Telemetry**: Stores recent `TickResult`s in a bounded ring buffer (`get_buffered_ticks(since_year=...)`) and reports live throughput (`actual_ticks_per_sec`, `avg_ticks_per_sec`, `last_tick_ms`, `avg_tick_ms`, `overrun_ticks`, `cadence_lagging`) via `get_status() -> RuntimeStatus`.

