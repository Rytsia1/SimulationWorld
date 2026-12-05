"""Benchmark sustained engine throughput, delta compression, bounded buffer & memory over multi-millennium runs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import statistics
import tempfile
import time
import tracemalloc

from simworld import (
    SessionStore,
    SimulationConfig,
    SimulationEngine,
    UpdateBuffer,
    WorldUpdateBuilder,
)


def run_benchmark(seed: int = 42, years: int = 2000, buffer_size: int = 512) -> dict[str, object]:
    tracemalloc.start()
    cfg = SimulationConfig(seed=seed, years=years, snapshot_interval=10)
    engine = SimulationEngine(cfg)
    builder = WorldUpdateBuilder(full_snapshot_interval=10)
    buf = UpdateBuffer(max_updates=buffer_size)

    tick_ms: list[float] = []
    snapshot_sizes: list[int] = []
    delta_sizes: list[int] = []
    processed = 0

    t_start = time.perf_counter()
    for _ in range(years):
        t0 = time.perf_counter()
        tick = engine.step_year(capture_snapshot=True)
        update = builder.build_from_tick(tick)
        buf.push(update)
        t1 = time.perf_counter()

        tick_ms.append((t1 - t0) * 1000.0)
        encoded_size = len(json.dumps(update.to_dict(), separators=(",", ":")))
        if update.kind == "snapshot":
            snapshot_sizes.append(encoded_size)
        else:
            delta_sizes.append(encoded_size)

        processed += 1
        if tick.extinct:
            break

    elapsed = max(1e-6, time.perf_counter() - t_start)
    cur_mem, peak_mem = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    # Measure checkpoint save & restore latency at end of long run
    with tempfile.TemporaryDirectory() as tmpdir:
        store = SessionStore(Path(tmpdir) / "bench.db")
        tc0 = time.perf_counter()
        ckpt = store.save_checkpoint("bench-session", engine, seq=processed, reason="benchmark")
        save_ms = (time.perf_counter() - tc0) * 1000.0

        tr0 = time.perf_counter()
        _, restored = store.restore_engine("bench-session")
        restore_ms = (time.perf_counter() - tr0) * 1000.0
        assert restored.world.year == engine.world.year

    sorted_ms = sorted(tick_ms)
    p50_ms = statistics.median(sorted_ms)
    p95_ms = sorted_ms[min(len(sorted_ms) - 1, int(len(sorted_ms) * 0.95))]
    max_ms = sorted_ms[-1]

    avg_snap_bytes = statistics.mean(snapshot_sizes) if snapshot_sizes else 0.0
    avg_delta_bytes = statistics.mean(delta_sizes) if delta_sizes else 0.0
    savings_pct = (
        (1.0 - (avg_delta_bytes / avg_snap_bytes)) * 100.0 if avg_snap_bytes > 0 else 0.0
    )

    return {
        "seed": seed,
        "years_processed": processed,
        "elapsed_seconds": round(elapsed, 3),
        "sustained_ticks_per_sec": round(processed / elapsed, 2),
        "tick_ms_p50": round(p50_ms, 3),
        "tick_ms_p95": round(p95_ms, 3),
        "tick_ms_max": round(max_ms, 3),
        "headroom_vs_20tps": round((processed / elapsed) / 20.0, 2),
        "buffered_updates": len(buf),
        "buffer_cap": buffer_size,
        "avg_snapshot_bytes": round(avg_snap_bytes, 1),
        "avg_delta_bytes": round(avg_delta_bytes, 1),
        "delta_bandwidth_savings_pct": round(savings_pct, 1),
        "checkpoint_bytes": ckpt.byte_size,
        "checkpoint_save_ms": round(save_ms, 2),
        "checkpoint_restore_ms": round(restore_ms, 2),
        "python_mem_current_mb": round(cur_mem / (1024 * 1024), 2),
        "python_mem_peak_mb": round(peak_mem / (1024 * 1024), 2),
        "total_events": len(engine.events),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark SimWorld live streaming engine & buffer.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--years", type=int, default=2000)
    parser.add_argument("--buffer-size", type=int, default=512)
    args = parser.parse_args()
    report = run_benchmark(seed=args.seed, years=args.years, buffer_size=args.buffer_size)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
