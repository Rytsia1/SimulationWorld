"""Unit & integration tests for Phase 1-3 upgrades:
- Event impact score calibration & crisis pacing cooldowns
- Rich Epoch summaries in extract_dynamic_ages_from_events
- v2 incremental checkpoint storage, rollback, storage stats & VACUUM
- Enriched build_overview() and live Export/Storage API endpoints
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from simworld.engine import SimulationConfig, SimulationEngine
from simworld.event_calibration import calibrate_impact_score
from simworld.extractor import extract_dynamic_ages_from_events
from simworld.overview import build_overview
from simworld.persistence import SessionStore, serialize_engine_state


class EventCalibrationTests(unittest.TestCase):
    def test_calibrate_impact_score_bands_and_context(self) -> None:
        self.assertLessEqual(calibrate_impact_score("TRADE_ROUTE_RESTORED", 7), 4)
        self.assertLessEqual(calibrate_impact_score("TRADE_SUPPLY_SHOCK", 8, "Unrest 55/100"), 5)
        self.assertEqual(calibrate_impact_score("TRADE_SUPPLY_SHOCK", 8, "Unrest 92/100"), 6)
        self.assertEqual(calibrate_impact_score("MAJOR_BATTLE", 8, "1,500 soldiers slain"), 8)
        self.assertEqual(calibrate_impact_score("MAJOR_BATTLE", 8, "120 soldiers slain"), 6)
        self.assertEqual(calibrate_impact_score("QUEST_COMPLETED", 8, "sealed an Abyssal Rift"), 7)
        self.assertEqual(calibrate_impact_score("QUEST_COMPLETED", 8, "cleared bandits"), 5)
        self.assertEqual(calibrate_impact_score("DRAGONBOND_FORGED", 10), 10)
        self.assertEqual(calibrate_impact_score("ABYSSAL_RIFT_OPENED", 10), 10)

    def test_700y_calibrated_distribution_determinism_and_epochs(self) -> None:
        eng1 = SimulationEngine(SimulationConfig(seed=42, years=700))
        res1 = eng1.run()
        eng2 = SimulationEngine(SimulationConfig(seed=42, years=700))
        res2 = eng2.run()

        # Determinism preserved
        self.assertEqual(len(res1.events), len(res2.events))
        self.assertEqual(
            [(e.year, e.event_type, e.impact_score) for e in res1.events[:50]],
            [(e.year, e.event_type, e.impact_score) for e in res2.events[:50]],
        )

        # Calibrated impact distribution (no longer 82% >= 6 or flooded with 9-10)
        total = max(1, len(res1.events))
        ge6_ratio = sum(1 for e in res1.events if e.impact_score >= 6) / total
        ge9_ratio = sum(1 for e in res1.events if e.impact_score >= 9) / total
        self.assertLess(ge6_ratio, 0.45, f"Expected impact>=6 share <45%, got {ge6_ratio:.2%}")
        self.assertLess(ge9_ratio, 0.05, f"Expected impact>=9 share <5%, got {ge9_ratio:.2%}")

        # Crisis pacing: Abyssal Rifts should respect ~90y world cooldown
        rift_years = [e.year for e in res1.events if e.event_type == "ABYSSAL_RIFT_OPENED"]
        for prev_y, next_y in zip(rift_years, rift_years[1:]):
            self.assertGreaterEqual(next_y - prev_y, 90)

        # Rich Epoch summaries
        ages = extract_dynamic_ages_from_events(res1.events, res1.years_simulated)
        self.assertGreaterEqual(len(ages), 2)
        for age in ages:
            self.assertIn("narrative", age)
            self.assertTrue(len(age["narrative"]) > 20)
            self.assertIn("stats", age)
            self.assertIn("highlights", age)
            self.assertIn("dominantRealms", age)

        # Enriched overview payload includes new backend systems + ages
        ov = build_overview(res1.world, res1.events)
        for key in (
            "ages",
            "artifacts",
            "ancientCivilizations",
            "ancientSettlements",
            "institutions",
            "discoveries",
            "memories",
            "consequences",
            "urbanDistricts",
        ):
            self.assertIn(key, ov)
        self.assertGreaterEqual(len(ov["ages"]), 2)


class IncrementalCheckpointV2Tests(unittest.TestCase):
    def test_v2_incremental_storage_rollback_and_vacuum(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "live_v2.db"
            store = SessionStore(db)
            eng = SimulationEngine(SimulationConfig(seed=42, years=260))

            for _ in range(80):
                eng.step_year()
            c1 = store.save_checkpoint("sessA", eng, seq=80, reason="auto", max_checkpoints=3)
            ev_count_80 = len(eng.events)

            for _ in range(80):
                eng.step_year()
            c2 = store.save_checkpoint("sessA", eng, seq=160, reason="auto", max_checkpoints=3)

            for _ in range(80):
                eng.step_year()
            c3 = store.save_checkpoint("sessA", eng, seq=240, reason="auto", max_checkpoints=3)

            # v2 checkpoint blob is substantially smaller than monolithic v1 blob
            v1_blob_size = len(serialize_engine_state(eng.export_state(include_history=True)))
            self.assertLess(c3.byte_size, v1_blob_size * 0.65)
            self.assertGreater(c2.checkpoint_id, c1.checkpoint_id)

            # Latest restore is bit-identical for subsequent ticks
            _info, restored = store.restore_engine("sessA")
            self.assertEqual(len(restored.events), len(eng.events))
            self.assertEqual(len(restored.snapshots), len(eng.snapshots))
            self.assertEqual(len(restored.settlement_snapshots), len(eng.settlement_snapshots))
            for _ in range(15):
                t_a = eng.step_year()
                t_b = restored.step_year()
                self.assertEqual(t_a.year, t_b.year)
                self.assertEqual([e.summary for e in t_a.events], [e.summary for e in t_b.events])

            # Historical rollback to c1 (Year 80) truncates events to exact Year-80 boundary
            _info1, restored_80 = store.restore_engine("sessA", checkpoint_id=c1.checkpoint_id)
            self.assertEqual(restored_80.world.year, 80)
            self.assertEqual(len(restored_80.events), ev_count_80)

            # Storage stats and vacuum with prune_inactive
            stats = store.get_storage_stats(active_session_ids={"sessA"})
            self.assertEqual(stats["session_count"], 1)
            self.assertEqual(stats["total_checkpoints"], 3)
            self.assertGreater(stats["sessions"][0]["map_bytes"], 0)
            self.assertGreater(stats["sessions"][0]["history_bytes"], 0)

            vac = store.vacuum(prune_inactive=True, active_session_ids=set())
            self.assertEqual(vac["pruned_sessions"], ["sessA"])
            stats_after = store.get_storage_stats()
            self.assertEqual(stats_after["session_count"], 0)


class LiveExportAndStorageApiTests(unittest.TestCase):
    def test_api_export_and_storage_endpoints(self) -> None:
        try:
            from fastapi.testclient import TestClient
            from simworld.api import create_app
        except ImportError:
            self.skipTest("fastapi / httpx not installed")

        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "api_live.db"
            app = create_app(db_path=db)
            with TestClient(app) as client:
                resp = client.post(
                    "/simulations",
                    json={"seed": 42, "years": 200, "auto_start": False},
                )
                self.assertEqual(resp.status_code, 201, resp.text)
                sid = resp.json()["session_id"]

                for _ in range(5):
                    r_step = client.post(f"/simulations/{sid}/step")
                    self.assertEqual(r_step.status_code, 200)

                r_ckpt = client.post(f"/simulations/{sid}/checkpoint")
                self.assertEqual(r_ckpt.status_code, 200)

                r_ov = client.get(f"/simulations/{sid}/overview")
                self.assertEqual(r_ov.status_code, 200)
                ov = r_ov.json()["overview"]
                self.assertIn("ages", ov)
                self.assertIn("institutions", ov)
                self.assertIn("urbanDistricts", ov)

                r_exp_json = client.get(f"/simulations/{sid}/export?format=json")
                self.assertEqual(r_exp_json.status_code, 200)
                parsed = json.loads(r_exp_json.content.decode("utf-8"))
                self.assertIn("metadata", parsed)
                self.assertIn("ages", parsed["metadata"])

                r_exp_db = client.get(f"/simulations/{sid}/export?format=db")
                self.assertEqual(r_exp_db.status_code, 200)
                self.assertTrue(r_exp_db.content.startswith(b"SQLite format 3\x00"))

                r_stats = client.get("/storage/stats")
                self.assertEqual(r_stats.status_code, 200)
                self.assertEqual(r_stats.json()["session_count"], 1)

                r_vac = client.post("/storage/vacuum", json={"prune_inactive": False})
                self.assertEqual(r_vac.status_code, 200)
                self.assertIn("after_bytes", r_vac.json())

                r_del = client.delete(f"/storage/sessions/{sid}")
                self.assertEqual(r_del.status_code, 200)


if __name__ == "__main__":
    unittest.main()
