"""Continuous fixed-cadence runtime for driving SimulationEngine.step_year()."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, replace
from enum import Enum
import threading
import time
from typing import TYPE_CHECKING, Callable

from simworld.engine import SimulationConfig, SimulationEngine, SimulationResult, TickResult
from simworld.updates import (
    UpdateBuffer,
    WorldUpdate,
    WorldUpdateBuilder,
    serialize_event,
    serialize_yearly_snapshot,
)

if TYPE_CHECKING:
    from simworld.persistence import CheckpointInfo, SessionStore


class RunnerState(str, Enum):
    """Lifecycle states of a SimulationRunner."""

    IDLE = "IDLE"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    STOPPED = "STOPPED"
    COMPLETED = "COMPLETED"


@dataclass(frozen=True)
class RunnerConfig:
    """Immutable configuration controlling the fixed backend simulation cadence."""

    target_ticks_per_sec: float = 20.0
    capture_snapshot: bool | None = True
    full_snapshot_interval: int = 10
    buffer_size: int = 512
    max_years: int | None = None
    throughput_window_sec: float = 2.0
    checkpoint_interval: int = 100
    max_checkpoints: int = 3

    def __post_init__(self) -> None:
        if self.target_ticks_per_sec <= 0:
            raise ValueError("target_ticks_per_sec must be > 0")
        if self.full_snapshot_interval < 1:
            raise ValueError("full_snapshot_interval must be >= 1")
        if self.buffer_size < 1:
            raise ValueError("buffer_size must be >= 1")
        if self.max_years is not None and self.max_years < 1:
            raise ValueError("max_years must be >= 1 when specified")
        if self.throughput_window_sec <= 0:
            raise ValueError("throughput_window_sec must be > 0")
        if self.checkpoint_interval < 0:
            raise ValueError("checkpoint_interval must be >= 0")
        if self.max_checkpoints < 1:
            raise ValueError("max_checkpoints must be >= 1")

    @property
    def tick_interval_sec(self) -> float:
        return 1.0 / self.target_ticks_per_sec


@dataclass(slots=True)
class RuntimeStatus:
    """Thread-safe snapshot of SimulationRunner status and throughput telemetry."""

    state: RunnerState
    seed: int
    simulation_year: int
    ticks_completed: int
    target_ticks_per_sec: float
    tick_interval_ms: float
    actual_ticks_per_sec: float
    avg_ticks_per_sec: float
    last_tick_ms: float
    avg_tick_ms: float
    overrun_ticks: int
    cadence_lagging: bool
    extinct: bool
    total_population: int
    active_settlements: int
    buffered_ticks: int
    latest_seq: int
    buffered_updates: int
    uptime_seconds: float

    def to_dict(self) -> dict[str, object]:
        """Serialize status into a JSON-compatible dictionary."""
        return {
            "state": self.state.value,
            "seed": self.seed,
            "simulation_year": self.simulation_year,
            "ticks_completed": self.ticks_completed,
            "target_ticks_per_sec": self.target_ticks_per_sec,
            "tick_interval_ms": self.tick_interval_ms,
            "actual_ticks_per_sec": self.actual_ticks_per_sec,
            "avg_ticks_per_sec": self.avg_ticks_per_sec,
            "last_tick_ms": self.last_tick_ms,
            "avg_tick_ms": self.avg_tick_ms,
            "overrun_ticks": self.overrun_ticks,
            "cadence_lagging": self.cadence_lagging,
            "extinct": self.extinct,
            "total_population": self.total_population,
            "active_settlements": self.active_settlements,
            "buffered_ticks": self.buffered_ticks,
            "latest_seq": self.latest_seq,
            "buffered_updates": self.buffered_updates,
            "uptime_seconds": self.uptime_seconds,
        }


TickListener = Callable[[TickResult], None]
UpdateListener = Callable[[WorldUpdate], None]


class SimulationRunner:
    """Runs SimulationEngine continuously on a fixed backend cadence in a background thread.

    The internal tick schedule (``runner_config.target_ticks_per_sec``) is strictly
    decoupled from frontend animation speeds (1x..20x). Consumers read buffered ticks
    via ``get_buffered_ticks()`` or subscribe via ``add_listener()``.
    """

    def __init__(
        self,
        sim_config: SimulationConfig,
        runner_config: RunnerConfig | None = None,
        on_tick: TickListener | None = None,
        *,
        initial_state: dict[str, object] | None = None,
        initial_seq: int = 0,
        session_store: SessionStore | None = None,
        session_id: str | None = None,
    ) -> None:
        self._sim_config = sim_config
        self._runner_config = runner_config or RunnerConfig()
        self._max_years = (
            self._runner_config.max_years
            if self._runner_config.max_years is not None
            else sim_config.years
        )

        self._lock = threading.RLock()
        self._cond = threading.Condition(self._lock)
        self._stop_requested = False
        self._thread: threading.Thread | None = None
        self._listeners: list[TickListener] = []
        self._update_listeners: list[UpdateListener] = []
        if on_tick is not None:
            self._listeners.append(on_tick)

        self._session_store = session_store
        self._session_id = session_id

        if initial_state is not None:
            self._engine = SimulationEngine.from_state(initial_state)
            self._sim_config = self._engine.config
            self._ticks_completed = self._engine._ticks_completed
        else:
            self._engine = SimulationEngine(self._sim_config)
            self._ticks_completed = 0

        self._state = (
            RunnerState.COMPLETED
            if (self._engine.world.extinct or self._ticks_completed >= self._max_years)
            else RunnerState.IDLE
        )
        self._buffer: deque[TickResult] = deque(maxlen=self._runner_config.buffer_size)
        self._update_builder = WorldUpdateBuilder(
            full_snapshot_interval=self._runner_config.full_snapshot_interval
        )
        if initial_seq > 0:
            self._update_builder.set_seq(initial_seq)
        self._update_buffer = UpdateBuffer(max_updates=self._runner_config.buffer_size)
        self._tick_timestamps: deque[float] = deque()
        self._overrun_ticks = 0
        self._last_tick_overran = False
        self._last_tick_ms = 0.0
        self._total_tick_sec = 0.0
        self._active_run_sec = 0.0
        self._run_segment_start: float | None = None
        self._last_checkpoint_year: int = self._ticks_completed if initial_state is not None else -1
        self._cadence_version: int = 0

        if self._session_store is not None and self._session_id is not None:
            self._session_store.upsert_session(
                session_id=self._session_id,
                seed=self._sim_config.seed,
                current_year=self._engine.world.year if self._ticks_completed > 0 else 0,
                status=self._state.value,
                config=self._serialize_session_config(),
                latest_seq=self._update_builder.latest_seq,
            )

    @property
    def runner_config(self) -> RunnerConfig:
        return self._runner_config

    @property
    def sim_config(self) -> SimulationConfig:
        return self._sim_config

    # ------------------------------------------------------------------
    # Lifecycle API
    # ------------------------------------------------------------------
    def start(self) -> None:
        """Start (or resume) continuous fixed-cadence execution in a background thread."""
        with self._cond:
            if self._state == RunnerState.COMPLETED:
                return
            if self._state == RunnerState.RUNNING:
                return
            if self._state == RunnerState.PAUSED:
                self._state = RunnerState.RUNNING
                self._run_segment_start = time.perf_counter()
                self._cond.notify_all()
                return

            self._stop_requested = False
            self._state = RunnerState.RUNNING
            self._run_segment_start = time.perf_counter()
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._run_loop,
                    name=f"SimWorldRunner-seed{self._sim_config.seed}",
                    daemon=True,
                )
                self._thread.start()
            self._cond.notify_all()

    def pause(self) -> None:
        """Pause continuous execution without tearing down the worker thread."""
        with self._cond:
            if self._state != RunnerState.RUNNING:
                return
            self._close_run_segment_locked()
            self._state = RunnerState.PAUSED
            self._maybe_auto_checkpoint_locked(reason="pause")
            self._cond.notify_all()

    def resume(self) -> None:
        """Resume continuous execution from PAUSED with a fresh tick deadline."""
        with self._cond:
            if self._state != RunnerState.PAUSED:
                return
            self._state = RunnerState.RUNNING
            self._run_segment_start = time.perf_counter()
            self._cond.notify_all()

    def set_target_ticks_per_sec(self, target_ticks_per_sec: float) -> float:
        """Dynamically adjust simulation tick cadence (years/sec) and wake the loop immediately."""
        tps = float(target_ticks_per_sec)
        if tps <= 0.0 or tps > 1000.0:
            raise ValueError("target_ticks_per_sec must be in (0, 1000]")
        with self._cond:
            self._runner_config = replace(self._runner_config, target_ticks_per_sec=tps)
            self._cadence_version += 1
            self._tick_timestamps.clear()
            self._cond.notify_all()
            return tps

    def stop(self, timeout: float = 2.0) -> None:
        """Stop the background worker thread cleanly."""
        with self._cond:
            self._close_run_segment_locked()
            self._stop_requested = True
            if self._state != RunnerState.COMPLETED:
                self._state = RunnerState.STOPPED
            thread = self._thread
            self._cond.notify_all()

        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=timeout)
            with self._cond:
                if not thread.is_alive():
                    self._thread = None

        with self._cond:
            self._maybe_auto_checkpoint_locked(reason="stop")

    def reset(self, seed: int | None = None) -> None:
        """Stop execution and reset engine, tick buffer, and telemetry to IDLE."""
        self.stop()
        with self._cond:
            if seed is not None:
                self._sim_config = replace(self._sim_config, seed=seed)
            self._engine = SimulationEngine(self._sim_config)
            self._state = RunnerState.IDLE
            self._stop_requested = False
            self._buffer.clear()
            self._update_builder.reset()
            self._update_buffer.clear()
            self._tick_timestamps.clear()
            self._ticks_completed = 0
            self._overrun_ticks = 0
            self._last_tick_overran = False
            self._last_tick_ms = 0.0
            self._total_tick_sec = 0.0
            self._active_run_sec = 0.0
            self._run_segment_start = None
            self._last_checkpoint_year = -1
            self._cond.notify_all()

    def step_once(self) -> TickResult:
        """Execute exactly one yearly tick synchronously (for debugging & testing).

        Allowed only when the runner is IDLE, PAUSED, STOPPED, or COMPLETED.
        Raises ``RuntimeError`` if called while RUNNING.
        """
        with self._cond:
            if self._state == RunnerState.RUNNING:
                raise RuntimeError(
                    "Cannot call step_once() while SimulationRunner is RUNNING; pause() or stop() first."
                )
            if self._state == RunnerState.COMPLETED:
                return TickResult(
                    year=self._engine.world.year,
                    events=[],
                    snapshot=None,
                    settlement_snapshots=[],
                    migration_year=False,
                    extinct=self._engine.world.extinct,
                    total_population=self._engine.world.total_population(),
                    active_settlements=len(self._engine.world.living_settlements()),
                )

            tick, update, tick_sec = self._execute_single_tick_locked()
            self._active_run_sec += tick_sec
            listeners = list(self._listeners)
            update_listeners = list(self._update_listeners)

        self._notify_listeners(listeners, tick)
        self._notify_update_listeners(update_listeners, update)
        return tick

    # ------------------------------------------------------------------
    # Consumers, Telemetry & Finalization
    # ------------------------------------------------------------------
    def add_listener(self, callback: TickListener) -> None:
        """Register a non-blocking tick listener invoked after each processed year."""
        with self._lock:
            if callback not in self._listeners:
                self._listeners.append(callback)

    def remove_listener(self, callback: TickListener) -> None:
        """Unregister a previously registered tick listener."""
        with self._lock:
            if callback in self._listeners:
                self._listeners.remove(callback)

    def add_update_listener(self, callback: UpdateListener) -> None:
        """Register a non-blocking WorldUpdate listener invoked after each processed year."""
        with self._lock:
            if callback not in self._update_listeners:
                self._update_listeners.append(callback)

    def remove_update_listener(self, callback: UpdateListener) -> None:
        """Unregister a previously registered WorldUpdate listener."""
        with self._lock:
            if callback in self._update_listeners:
                self._update_listeners.remove(callback)

    def get_buffered_ticks(self, since_year: int = 0) -> list[TickResult]:
        """Return buffered TickResults with ``tick.year > since_year`` in chronological order."""
        with self._lock:
            if since_year <= 0:
                return list(self._buffer)
            return [t for t in self._buffer if t.year > since_year]

    def get_updates_since(self, last_seq: int = 0) -> tuple[list[WorldUpdate], bool]:
        """Return ``(updates, resync_required)`` from the bounded WorldUpdate buffer."""
        return self._update_buffer.get_since(last_seq=last_seq)

    def get_latest_snapshot_update(self) -> WorldUpdate | None:
        """Return a full-snapshot WorldUpdate representing the latest state for reconnecting clients."""
        return self._update_buffer.latest_snapshot_update()

    def get_status(self) -> RuntimeStatus:
        """Return a consistent, thread-safe snapshot of runtime status & throughput."""
        with self._lock:
            now = time.perf_counter()
            uptime = self._active_run_sec
            if self._run_segment_start is not None:
                uptime += max(0.0, now - self._run_segment_start)

            window = self._runner_config.throughput_window_sec
            cutoff = now - window
            while self._tick_timestamps and self._tick_timestamps[0] < cutoff:
                self._tick_timestamps.popleft()

            if len(self._tick_timestamps) >= 2:
                span = max(1e-6, self._tick_timestamps[-1] - self._tick_timestamps[0])
                actual_tps = (len(self._tick_timestamps) - 1) / span
            elif len(self._tick_timestamps) == 1 and uptime > 0:
                actual_tps = 1.0 / max(uptime, self._runner_config.tick_interval_sec)
            else:
                actual_tps = 0.0

            avg_tps = (self._ticks_completed / uptime) if uptime > 0 else 0.0
            avg_tick_ms = (
                (self._total_tick_sec / self._ticks_completed) * 1000.0
                if self._ticks_completed > 0
                else 0.0
            )
            target_tps = self._runner_config.target_ticks_per_sec
            cadence_lagging = self._last_tick_overran or (
                self._state == RunnerState.RUNNING
                and len(self._tick_timestamps) >= 3
                and actual_tps < target_tps * 0.85
            )
            living = self._engine.world.living_settlements()
            total_pop = sum(s.population for s in living)
            sim_year = self._engine.world.year if self._ticks_completed > 0 else 0

            return RuntimeStatus(
                state=self._state,
                seed=self._sim_config.seed,
                simulation_year=sim_year,
                ticks_completed=self._ticks_completed,
                target_ticks_per_sec=target_tps,
                tick_interval_ms=round(self._runner_config.tick_interval_sec * 1000.0, 3),
                actual_ticks_per_sec=round(actual_tps, 2),
                avg_ticks_per_sec=round(avg_tps, 2),
                last_tick_ms=round(self._last_tick_ms, 3),
                avg_tick_ms=round(avg_tick_ms, 3),
                overrun_ticks=self._overrun_ticks,
                cadence_lagging=cadence_lagging,
                extinct=self._engine.world.extinct,
                total_population=total_pop,
                active_settlements=len(living),
                buffered_ticks=len(self._buffer),
                latest_seq=self._update_buffer.latest_seq,
                buffered_updates=len(self._update_buffer),
                uptime_seconds=round(uptime, 4),
            )

    def finalize(self) -> SimulationResult:
        """Build a SimulationResult from the underlying engine state."""
        with self._lock:
            now = time.perf_counter()
            uptime = self._active_run_sec
            if self._run_segment_start is not None:
                uptime += max(0.0, now - self._run_segment_start)
            return self._engine.finalize(elapsed_seconds=uptime)

    def get_world_metadata(self) -> dict[str, object]:
        """Return static/initial world map metadata for live client initialization."""
        with self._lock:
            w = self._engine.world
            return {
                "width": w.map_width,
                "height": w.map_height,
                "seed": w.seed,
                "years": self._sim_config.years,
                "dangerCorridorX": w.danger_corridor_x,
                "biomeGrid": w.world_map.to_compact_dict() if w.world_map is not None else None,
                "regions": [
                    {
                        "id": r.id,
                        "name": r.name,
                        "biome": r.biome.value,
                        "x": r.x,
                        "y": r.y,
                        "isDangerZone": r.is_danger_zone,
                    }
                    for r in w.regions.values()
                ],
            }

    def get_overview(self) -> dict[str, object]:
        """Notables, realms, wars and culture/faith data for the visualizer (on demand, never per tick)."""
        from simworld.overview import build_overview

        with self._lock:
            return build_overview(self._engine.world, self._engine.events)

    def get_history(
        self,
        *,
        since_event_id: int = 0,
        include_snapshots: bool = True,
    ) -> dict[str, object]:
        """Return authoritative historical events (100% lossless) and keyframe snapshots from Year 1."""
        with self._lock:
            events_out = [
                serialize_event(ev)
                for ev in self._engine.events
                if ev.id > since_event_id
            ]
            snapshots_out: list[dict[str, object]] = []
            if include_snapshots:
                ss_by_year: dict[int, list[object]] = {}
                for ss in self._engine.settlement_snapshots:
                    ss_by_year.setdefault(ss.year, []).append(ss)
                seen_years: set[int] = set()
                for sn in self._engine.snapshots:
                    snapshots_out.append(
                        serialize_yearly_snapshot(sn, ss_by_year.get(sn.year, []))  # type: ignore[arg-type]
                    )
                    seen_years.add(sn.year)
                latest_upd = self._update_buffer.latest_snapshot_update()
                if latest_upd is not None and latest_upd.snapshot is not None:
                    ly = int(latest_upd.snapshot.get("year", 0))
                    if ly > 0 and ly not in seen_years:
                        snapshots_out.append(dict(latest_upd.snapshot))
            sim_year = self._engine.world.year if self._ticks_completed > 0 else 0
            return {
                "simulation_year": sim_year,
                "latest_seq": self._update_builder.latest_seq,
                "total_events": len(self._engine.events),
                "events": events_out,
                "snapshots": snapshots_out,
            }

    def export_dataset(self, fmt: str, out_path: str) -> str:
        """Export the live simulation's current state to a portable SQLite .db or _web.json file."""
        from pathlib import Path
        from simworld.storage import export_web_json, save_simulation

        result = self.finalize()
        dest = Path(out_path)
        if fmt == "db":
            save_simulation(result, dest, export_jsonl=False)
            return str(dest)
        if fmt == "json":
            export_web_json(result, dest)
            return str(dest)
        raise ValueError(f"Unsupported export format: {fmt!r}")

    def save_checkpoint(self, reason: str = "manual") -> CheckpointInfo | None:
        """Persist a full lossless checkpoint of the current engine state to SessionStore."""
        with self._lock:
            if self._session_store is None or self._session_id is None:
                return None
            return self._save_checkpoint_locked(reason=reason)

    def _serialize_session_config(self) -> dict[str, object]:
        return {
            "seed": self._sim_config.seed,
            "years": self._sim_config.years,
            "snapshot_interval": self._sim_config.snapshot_interval,
            "map_width": self._sim_config.map_width,
            "map_height": self._sim_config.map_height,
            "geography_profile": self._sim_config.geography_profile,
            "max_active_settlements": self._sim_config.max_active_settlements,
            "target_ticks_per_sec": self._runner_config.target_ticks_per_sec,
            "full_snapshot_interval": self._runner_config.full_snapshot_interval,
            "buffer_size": self._runner_config.buffer_size,
            "checkpoint_interval": self._runner_config.checkpoint_interval,
            "max_checkpoints": self._runner_config.max_checkpoints,
        }

    def _save_checkpoint_locked(self, reason: str) -> CheckpointInfo | None:
        if self._session_store is None or self._session_id is None:
            return None
        info = self._session_store.save_checkpoint(
            self._session_id,
            self._engine,
            seq=self._update_builder.latest_seq,
            status=self._state.value,
            reason=reason,
            max_checkpoints=self._runner_config.max_checkpoints,
            config=self._serialize_session_config(),
        )
        self._last_checkpoint_year = self._ticks_completed
        return info

    def _maybe_auto_checkpoint_locked(self, reason: str) -> None:
        if self._session_store is None or self._session_id is None:
            return
        if self._ticks_completed <= 0 or self._ticks_completed == self._last_checkpoint_year:
            self._session_store.update_session_progress(
                self._session_id,
                current_year=self._engine.world.year if self._ticks_completed > 0 else 0,
                status=self._state.value,
                latest_seq=self._update_builder.latest_seq,
            )
            return
        self._save_checkpoint_locked(reason=reason)

    # ------------------------------------------------------------------
    # Internal Worker Loop & Helpers
    # ------------------------------------------------------------------
    def _close_run_segment_locked(self) -> None:
        if self._run_segment_start is not None:
            self._active_run_sec += max(0.0, time.perf_counter() - self._run_segment_start)
            self._run_segment_start = None

    def _execute_single_tick_locked(self) -> tuple[TickResult, WorldUpdate, float]:
        t0 = time.perf_counter()
        tick = self._engine.step_year(capture_snapshot=self._runner_config.capture_snapshot)
        update = self._update_builder.build_from_tick(tick)
        self._update_buffer.push(update)
        t1 = time.perf_counter()
        elapsed = t1 - t0

        self._ticks_completed += 1
        self._last_tick_ms = elapsed * 1000.0
        self._total_tick_sec += elapsed
        self._tick_timestamps.append(t1)
        self._buffer.append(tick)

        if tick.extinct or self._ticks_completed >= self._max_years:
            self._close_run_segment_locked()
            self._state = RunnerState.COMPLETED
            self._maybe_auto_checkpoint_locked(reason="completed")
        elif (
            self._runner_config.checkpoint_interval > 0
            and self._ticks_completed % self._runner_config.checkpoint_interval == 0
        ):
            self._maybe_auto_checkpoint_locked(reason="periodic")

        return tick, update, elapsed

    @staticmethod
    def _notify_listeners(listeners: list[TickListener], tick: TickResult) -> None:
        for cb in listeners:
            cb(tick)

    @staticmethod
    def _notify_update_listeners(listeners: list[UpdateListener], update: WorldUpdate) -> None:
        for cb in listeners:
            cb(update)

    def _run_loop(self) -> None:
        next_deadline = time.perf_counter()
        seen_cadence_version = self._cadence_version

        while True:
            with self._cond:
                while self._state == RunnerState.PAUSED and not self._stop_requested:
                    self._cond.wait()
                    # Reset deadline on resume so pausing never triggers burst catch-up
                    next_deadline = time.perf_counter()
                    seen_cadence_version = self._cadence_version

                if self._stop_requested or self._state != RunnerState.RUNNING:
                    break

                if self._cadence_version != seen_cadence_version:
                    seen_cadence_version = self._cadence_version
                    next_deadline = time.perf_counter()

                interval = self._runner_config.tick_interval_sec
                tick, update, _ = self._execute_single_tick_locked()
                listeners = list(self._listeners)
                update_listeners = list(self._update_listeners)
                completed_now = self._state == RunnerState.COMPLETED

            self._notify_listeners(listeners, tick)
            self._notify_update_listeners(update_listeners, update)

            if completed_now:
                break

            next_deadline += interval
            now = time.perf_counter()

            with self._cond:
                if self._stop_requested or self._state != RunnerState.RUNNING:
                    continue
                if self._cadence_version != seen_cadence_version:
                    seen_cadence_version = self._cadence_version
                    next_deadline = time.perf_counter()
                    continue

                if now >= next_deadline:
                    # Anti-spiral-of-death: record overrun and re-anchor deadline without bursting
                    self._overrun_ticks += 1
                    self._last_tick_overran = True
                    next_deadline = now
                else:
                    self._last_tick_overran = False
                    remaining = next_deadline - now
                    if remaining > 0:
                        self._cond.wait(timeout=remaining)
                        if self._cadence_version != seen_cadence_version:
                            seen_cadence_version = self._cadence_version
                            next_deadline = time.perf_counter()


def measure_max_tick_throughput(
    seed: int = 42,
    years: int = 200,
    capture_snapshot: bool = True,
) -> dict[str, float]:
    """Benchmark unthrottled CPU tick throughput (years/sec) for SimulationEngine.step_year()."""
    cfg = SimulationConfig(seed=seed, years=years)
    engine = SimulationEngine(cfg)
    t0 = time.perf_counter()
    processed = 0
    for _ in range(years):
        tick = engine.step_year(capture_snapshot=capture_snapshot)
        processed += 1
        if tick.extinct:
            break
    elapsed = max(1e-6, time.perf_counter() - t0)
    tps = processed / elapsed
    avg_tick_ms = (elapsed / max(1, processed)) * 1000.0
    return {
        "years_processed": float(processed),
        "elapsed_seconds": round(elapsed, 4),
        "ticks_per_sec": round(tps, 2),
        "avg_tick_ms": round(avg_tick_ms, 3),
    }
