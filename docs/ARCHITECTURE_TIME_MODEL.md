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

---

## World Update & Data Buffer Contract (`updates.py` & `updateBuffer.ts`)

Every yearly tick emitted by `SimulationRunner` is wrapped into a sequenced `WorldUpdate`:

- **Monotonic Sequence (`seq`)**: Strictly increasing integer (`1, 2, 3, ...`) enabling duplicate suppression (`seq <= lastSeq`) and gap detection (`seq > lastSeq + 1`).
- **Full Snapshot Keyframes vs. Compact Deltas**:
  - `kind: "snapshot"` is emitted on Year 1, every `full_snapshot_interval` years (default `10`), migration years, and extinction.
  - `kind: "delta"` is emitted on intermediate years, carrying only changed world fields, minimal per-settlement patches (`settlementPatches`), removals (`settlementRemoved`), and **100% of yearly events** so important history is never lost.
- **Anchor-Safe Bounded Retention**:
  - Backend `UpdateBuffer` keeps a bounded window (`max_updates=512`) plus a synthetic latest full-snapshot keyframe so reconnecting clients that fell behind receive `resync_required=True` starting from a full keyframe.
  - Frontend `WorldUpdateBuffer` (`web/src/data/updateBuffer.ts`) reconstructs 1-year `SnapshotFrame`s for smooth interpolation, clamps `displayYear <= simulationYear`, and prunes old frames beyond `maxFrames` while preserving the nearest keyframe at or before `displayYear` and prioritizing high-impact events (`impact_score >= 7`) up to `maxEvents`.

---

## Live Backend API & Worker Process Isolation (`worker.py`, `sessions.py`, `api.py`)

- **Worker Process Isolation**: Each simulation session spawns its own dedicated `multiprocessing.Process` (`src/simworld/worker.py`) executing `SimulationRunner`, isolating CPU-bound ticks from FastAPI's `asyncio` event loop and eliminating Python GIL contention across multiple concurrent sessions.
- **REST Lifecycle Endpoints** (`src/simworld/api.py`, intentionally without any animation-speed endpoint):
  - `POST /simulations` — create a new isolated session.
  - `GET /simulations` / `GET /simulations/{id}` — inspect active sessions and runtime status.
  - `POST /simulations/{id}/pause` / `POST /simulations/{id}/resume` — pause or resume fixed-cadence execution.
  - `POST /simulations/{id}/step` — advance exactly 1 year manually (`409 Conflict` if currently running).
  - `DELETE /simulations/{id}` — stop worker process and remove session.
- **WebSocket Streaming & Reconnect (`WS /ws/simulations/{id}?last_seq=N`)**:
  - Disconnecting a browser detaches only its subscriber queue; the worker process and `UpdateBuffer` keep running.
  - On connect/reconnect, the server sends `init`, checks `UpdateBuffer.get_since(last_seq)`, streams missed updates if in-window (or sends `resync` + full snapshot keyframe if out-of-window), and seamlessly continues live streaming (`update`, `status`, `error`).

---

## Persistence, Checkpoints & Deterministic Restore (`persistence.py`)

- **Session Metadata (`sessions` table)**: Persists `session_id`, `seed`, `current_year`, `status`, `created_at`, `updated_at`, `config_json`, and `latest_seq` in SQLite (WAL mode).
- **Lossless Engine State Serialization**: `SimulationEngine.export_state()` / `SimulationEngine.from_state()` captures the complete world, `WorldMap`, exact `rng.getstate()`, cooldowns, internal counters, character/house indexes, `CausalityTracker`, events, and snapshots using an allow-listed typed JSON codec compressed with `zlib` (zero `pickle` risk).
- **Periodic & Lifecycle Checkpoints**: `SimulationRunner` automatically saves checkpoints every `checkpoint_interval` years (default `50`) plus on `pause()`, `stop()`, and `COMPLETED`, retaining the newest `max_checkpoints` (default `10`) rows per session.
- **Restore & Resume**: `SessionStore.restore_engine()` and REST endpoints (`POST /simulations/{id}/checkpoint`, `GET /simulations/{id}/checkpoints`, `POST /simulations/{id}/restore`) restore an engine directly to the checkpoint year without replaying history, continuing with bit-exact determinism.

---

## Separated Animation Controls & Throughput Awareness (`animationState.ts`, `TimelineScrubber.tsx`, `LiveControlBar.tsx`)

- **Strict Control Separation**:
  - **Simulation Controls** (`LiveControlBar`): `Pause Simulation`, `Resume Simulation`, and `Step Year` govern the backend worker process only.
  - **Animation Controls** (`TimelineScrubber`): `Pause Animation`, `Resume Animation`, `Anim Speed` (`1× | 2× | 4× | 8× | 16× | 20×`), and `Follow Live` govern `useAnimationController` (`displayYear`) only.
- **5-State Buffer Status**: `Playing`, `Paused`, `Catching up`, `Waiting for new data`, and `Disconnected`.
- **Independent Throughput Measurement**: Backend `actual_ticks_per_sec` and frontend `effectiveDisplayRate` (`displayYear/sec`) are measured separately; when `selectedAnimationSpeed > engineActualTps`, the UI flags `Throughput-Limited` and clamps cleanly at the live edge without extrapolating future years.





