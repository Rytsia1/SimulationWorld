"""One-command Cross-Subsystem Interaction Verification & 10,000-Year Benchmark Harness.

Usage (from repository root):
    $env:PYTHONPATH = "src"
    python scripts/verify_interactions.py
"""

from __future__ import annotations

import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from simworld.engine import SimulationConfig, SimulationEngine


def run_interaction_suite() -> bool:
    print("=== 1. CROSS-SUBSYSTEM INTERACTION TEST SUITE (tests/test_interactions.py) ===")
    loader = unittest.TestLoader()
    suite = loader.discover(str(ROOT / "tests"), pattern="test_interactions.py")
    runner = unittest.TextTestRunner(verbosity=2)
    res = runner.run(suite)
    return res.wasSuccessful()


def run_multi_seed_matrix() -> bool:
    print("\n=== 2. MULTI-SEED EMERGENT INTERACTION MATRIX (3 Seeds x 2,000 Years) ===")
    header = (
        f"{'Seed':>4} | {'Time':>6} | {'Events':>6} | {'Linked%':>7} | {'MaxCh':>5} | "
        f"{'Shocks':>6} | {'GuildL':>6} | {'Migrat':>6} | {'QuestD':>6} | {'HybCul':>6}"
    )
    print(header)
    print("-" * len(header))
    all_ok = True
    for seed in (7, 42, 99):
        res = SimulationEngine(SimulationConfig(seed=seed, years=2000)).run()
        st = res.stats
        tot = max(1, int(st["total_events"]))
        linked_pct = 100.0 * int(st["causal_links_total"]) / tot
        max_ch = int(st["longest_causal_chain"])
        print(
            f"{seed:4d} | {res.elapsed_seconds:5.2f}s | {tot:6d} | {linked_pct:6.1f}% | {max_ch:5d} | "
            f"{int(st['trade_supply_shocks']):6d} | {int(st['guild_leverages']):6d} | "
            f"{int(st['migration_waves_total']):6d} | {int(st['quests_completed']):6d} | "
            f"{int(st['cultures_hybridized']):6d}"
        )
        if max_ch < 4 or int(st["migration_waves_total"]) == 0 or int(st["quests_completed"]) == 0:
            all_ok = False
    return all_ok


def run_determinism_and_10k_benchmark() -> bool:
    print("\n=== 3. DETERMINISM CHECK (2x 1,000y) & 10,000-YEAR PERFORMANCE BUDGET ===")
    r1 = SimulationEngine(SimulationConfig(seed=42, years=1000)).run()
    r2 = SimulationEngine(SimulationConfig(seed=42, years=1000)).run()
    det_ok = (
        len(r1.events) == len(r2.events)
        and r1.stats["final_population"] == r2.stats["final_population"]
        and r1.stats["causal_links_total"] == r2.stats["causal_links_total"]
        and [(e.id, e.year, e.event_type, e.cause_event_id) for e in r1.events]
        == [(e.id, e.year, e.event_type, e.cause_event_id) for e in r2.events]
    )
    print(f"  Determinism (seed=42, 1,000y): {'PASS' if det_ok else 'FAIL'} ({len(r1.events):,} identical events)")

    t0 = time.perf_counter()
    r10k = SimulationEngine(SimulationConfig(seed=42, years=10_000)).run()
    dt = time.perf_counter() - t0
    perf_ok = dt < 60.0 and r10k.outcome in ("SURVIVED", "EXTINCTION")
    print(
        f"  10,000-Year Benchmark        : {'PASS' if perf_ok else 'FAIL'} "
        f"({dt:.2f}s < 60.0s | Outcome: {r10k.outcome} | Final Pop: {r10k.stats['final_population']:,} | "
        f"Longest Chain: {r10k.stats['longest_causal_chain']} steps)"
    )
    return det_ok and perf_ok


def main() -> int:
    ok1 = run_interaction_suite()
    ok2 = run_multi_seed_matrix()
    ok3 = run_determinism_and_10k_benchmark()
    overall = ok1 and ok2 and ok3
    print("\n============================================================")
    print(f"OVERALL VERIFICATION STATUS: {'PASS' if overall else 'FAIL'}")
    print("============================================================")
    return 0 if overall else 1


if __name__ == "__main__":
    raise SystemExit(main())
