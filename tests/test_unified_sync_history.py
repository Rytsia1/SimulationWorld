"""Tests for Unified Simulation-Animation Sync & Lossless History Backfill:
- SimulationRunner.set_target_ticks_per_sec() instant dynamic cadence adjustment
- SimulationRunner.get_history() complete Year-1..N event & keyframe retrieval
- REST POST /simulations/{id}/cadence and GET /simulations/{id}/history
"""

from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

from simworld.engine import SimulationConfig
from simworld.runtime import RunnerConfig, SimulationRunner


class UnifiedSyncRunnerTests(unittest.TestCase):
    def test_dynamic_cadence_wakes_immediately_without_deadlock(self) -> None:
        runner = SimulationRunner(
            sim_config=SimulationConfig(seed=42, years=200),
            runner_config=RunnerConfig(target_ticks_per_sec=1.0, capture_snapshot=True),
        )
        try:
            runner.start()
            time.sleep(0.15)
            # Switching from 1 tps (1.0s wait) to 60 tps should wake _cond immediately
            t0 = time.perf_counter()
            applied = runner.set_target_ticks_per_sec(60.0)
            self.assertEqual(applied, 60.0)
            self.assertEqual(runner.get_status().target_ticks_per_sec, 60.0)

            deadline = time.perf_counter() + 2.0
            while runner.get_status().simulation_year < 8 and time.perf_counter() < deadline:
                time.sleep(0.05)
            elapsed = time.perf_counter() - t0
            self.assertGreaterEqual(runner.get_status().simulation_year, 8)
            self.assertLess(elapsed, 2.0)

            with self.assertRaises(ValueError):
                runner.set_target_ticks_per_sec(0.0)
        finally:
            runner.stop()

    def test_get_history_returns_complete_events_and_keyframes(self) -> None:
        runner = SimulationRunner(
            sim_config=SimulationConfig(seed=42, years=200, snapshot_interval=10),
            runner_config=RunnerConfig(target_ticks_per_sec=20.0, capture_snapshot=True),
        )
        try:
            for _ in range(25):
                runner.step_once()

            full = runner.get_history(since_event_id=0, include_snapshots=True)
            self.assertEqual(full["simulation_year"], 25)
            self.assertEqual(len(full["events"]), full["total_events"])
            self.assertGreater(len(full["events"]), 5)
            # First event is from Year 1
            self.assertEqual(full["events"][0]["year"], 1)
            # Keyframe snapshots cover Year 1, 10, 20, plus latest Year 25
            snap_years = [s["year"] for s in full["snapshots"]]
            self.assertIn(1, snap_years)
            self.assertIn(10, snap_years)
            self.assertIn(20, snap_years)

            # Incremental since_event_id filtering
            mid_id = full["events"][len(full["events"]) // 2]["id"]
            partial = runner.get_history(since_event_id=mid_id, include_snapshots=False)
            self.assertEqual(partial["snapshots"], [])
            self.assertTrue(all(ev["id"] > mid_id for ev in partial["events"]))
        finally:
            runner.stop()


class UnifiedSyncApiTests(unittest.TestCase):
    def test_rest_cadence_and_history_endpoints_with_restore(self) -> None:
        try:
            from fastapi.testclient import TestClient
            from simworld.api import create_app
        except ImportError:
            self.skipTest("fastapi / httpx not installed")

        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "sync_api.db"
            app = create_app(db_path=db)
            with TestClient(app) as client:
                r = client.post(
                    "/simulations",
                    json={"seed": 42, "years": 200, "target_ticks_per_sec": 4.0, "auto_start": False},
                )
                self.assertEqual(r.status_code, 201, r.text)
                sid = r.json()["session_id"]

                for _ in range(12):
                    self.assertEqual(client.post(f"/simulations/{sid}/step").status_code, 200)

                # Dynamically adjust cadence via POST /cadence
                r_cad = client.post(f"/simulations/{sid}/cadence", json={"target_ticks_per_sec": 8.0})
                self.assertEqual(r_cad.status_code, 200, r_cad.text)
                self.assertEqual(r_cad.json()["target_ticks_per_sec"], 8.0)
                self.assertEqual(r_cad.json()["status"]["target_ticks_per_sec"], 8.0)

                # Fetch complete history via GET /history
                r_hist = client.get(f"/simulations/{sid}/history")
                self.assertEqual(r_hist.status_code, 200, r_hist.text)
                hist = r_hist.json()
                self.assertEqual(hist["simulation_year"], 12)
                self.assertEqual(len(hist["events"]), hist["total_events"])
                self.assertGreater(len(hist["snapshots"]), 0)

                # Checkpoint, restore, and verify /history STILL returns 100% of Year-1..12 events!
                self.assertEqual(client.post(f"/simulations/{sid}/checkpoint").status_code, 200)
                r_rest = client.post(f"/simulations/{sid}/restore", json={"auto_start": False})
                self.assertEqual(r_rest.status_code, 200, r_rest.text)

                r_hist2 = client.get(f"/simulations/{sid}/history")
                self.assertEqual(r_hist2.status_code, 200)
                self.assertEqual(r_hist2.json()["total_events"], hist["total_events"])
                self.assertEqual(
                    [e["id"] for e in r_hist2.json()["events"]],
                    [e["id"] for e in hist["events"]],
                )

                client.delete(f"/simulations/{sid}")


if __name__ == "__main__":
    unittest.main()
