"""Tests for SQLite session persistence, lossless engine checkpoints, and bit-exact restore/resume."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from fastapi.testclient import TestClient

from simworld import (
    RunnerConfig,
    SessionStore,
    SimulationConfig,
    SimulationEngine,
    SimulationRunner,
)
from simworld.api import create_app


class PersistenceAndCheckpointTests(unittest.TestCase):
    def test_checkpoint_restore_and_resume_bit_exact_determinism(self) -> None:
        """200y -> save checkpoint -> restore -> +200y MUST match an uninterrupted 400y run identically."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "sessions.db"
            store = SessionStore(db_path)

            # Reference: uninterrupted 400-year run
            cfg = SimulationConfig(seed=42, years=400, snapshot_interval=10)
            engine_ref = SimulationEngine(cfg)
            res_ref = engine_ref.run()

            # Split run: 200 years -> save checkpoint -> restore into new engine -> +200 years
            engine_part1 = SimulationEngine(cfg)
            for _ in range(200):
                tick = engine_part1.step_year()
                if tick.extinct:
                    break

            ckpt = store.save_checkpoint(
                "sess-det-42",
                engine_part1,
                seq=200,
                status="PAUSED",
                reason="manual",
            )
            self.assertEqual(ckpt.year, engine_part1.world.year)
            self.assertGreater(ckpt.byte_size, 0)

            loaded_info, engine_restored = store.restore_engine("sess-det-42")
            self.assertEqual(loaded_info.checkpoint_id, ckpt.checkpoint_id)
            self.assertEqual(engine_restored.world.year, engine_part1.world.year)
            self.assertEqual(engine_restored.rng.getstate(), engine_part1.rng.getstate())

            # Resume for remaining 200 years without replaying Years 1..200
            remaining = 400 - engine_restored._ticks_completed
            for _ in range(remaining):
                tick = engine_restored.step_year()
                if tick.extinct:
                    break
            res_restored = engine_restored.finalize()

            # 1. Exact RNG internal state + subsequent draw
            self.assertEqual(engine_restored.rng.getstate(), engine_ref.rng.getstate())
            self.assertEqual(engine_restored.rng.random(), engine_ref.rng.random())

            # 2. World state, counters, cooldowns, character/house indexes
            self.assertEqual(res_restored.years_simulated, res_ref.years_simulated)
            self.assertEqual(res_restored.outcome, res_ref.outcome)
            self.assertEqual(res_restored.world.total_population(), res_ref.world.total_population())
            self.assertEqual(engine_restored._expedition_cd, engine_ref._expedition_cd)
            self.assertEqual(engine_restored._bond_cd, engine_ref._bond_cd)
            self.assertEqual(engine_restored._war_cd, engine_ref._war_cd)
            self.assertEqual(engine_restored._living_char_ids, engine_ref._living_char_ids)
            self.assertEqual(engine_restored._active_houses, engine_ref._active_houses)
            self.assertEqual(engine_restored._existing_houses, engine_ref._existing_houses)

            # 3. CausalityTracker internal state
            self.assertEqual(
                engine_restored._causality.linked_count,
                engine_ref._causality.linked_count,
            )
            self.assertEqual(
                engine_restored._causality.max_chain_depth,
                engine_ref._causality.max_chain_depth,
            )
            self.assertEqual(
                engine_restored._causality.root_ids_with_children,
                engine_ref._causality.root_ids_with_children,
            )

            # 4. Complete event history & causality links
            self.assertEqual(len(res_restored.events), len(res_ref.events))
            for e_res, e_ref in zip(res_restored.events, res_ref.events):
                self.assertEqual(
                    (
                        e_res.id,
                        e_res.year,
                        e_res.event_type,
                        e_res.impact_score,
                        e_res.actor_ids,
                        e_res.settlement_id,
                        e_res.summary,
                        e_res.cause_event_id,
                        e_res.root_event_id,
                        e_res.cause_relation,
                    ),
                    (
                        e_ref.id,
                        e_ref.year,
                        e_ref.event_type,
                        e_ref.impact_score,
                        e_ref.actor_ids,
                        e_ref.settlement_id,
                        e_ref.summary,
                        e_ref.cause_event_id,
                        e_ref.root_event_id,
                        e_ref.cause_relation,
                    ),
                )

            # 5. Snapshots & aggregate stats
            self.assertEqual(res_restored.snapshots, res_ref.snapshots)
            self.assertEqual(res_restored.settlement_snapshots, res_ref.settlement_snapshots)
            stats_restored = {k: v for k, v in res_restored.stats.items() if k != "elapsed_seconds"}
            stats_ref = {k: v for k, v in res_ref.stats.items() if k != "elapsed_seconds"}
            self.assertEqual(stats_restored, stats_ref)

    def test_periodic_checkpoints_and_rolling_retention(self) -> None:
        """Verify periodic checkpoints every N years, rolling max_checkpoints retention, and session metadata."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "runner_checkpoints.db"
            store = SessionStore(db_path)

            runner = SimulationRunner(
                sim_config=SimulationConfig(seed=7, years=100),
                runner_config=RunnerConfig(
                    target_ticks_per_sec=20.0,
                    capture_snapshot=True,
                    checkpoint_interval=10,
                    max_checkpoints=3,
                ),
                session_store=store,
                session_id="sess-rolling",
            )
            try:
                for _ in range(45):
                    runner.step_once()
                runner.stop()

                meta = store.get_session_meta("sess-rolling")
                self.assertIsNotNone(meta)
                assert meta is not None
                self.assertEqual(meta.seed, 7)
                self.assertEqual(meta.current_year, 45)
                self.assertEqual(meta.status, "STOPPED")
                self.assertEqual(meta.latest_seq, 45)
                self.assertTrue(bool(meta.created_at))
                self.assertTrue(bool(meta.updated_at))

                # Periodic checkpoints at 10, 20, 30, 40 + stop at 45 -> capped to newest 3 (30, 40, 45)
                ckpts = store.list_checkpoints("sess-rolling")
                self.assertEqual(len(ckpts), 3)
                self.assertEqual([c.year for c in ckpts], [45, 40, 30])
            finally:
                runner.stop()

    def test_api_checkpoint_restart_and_restore_resume(self) -> None:
        """Verify REST checkpoint, simulated server restart, and POST /restore resuming from saved year."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "api_sessions.db"

            # Server instance #1: create session, step 15 years, checkpoint manually, then shut down
            with TestClient(create_app(db_path=db_path)) as client1:
                create_resp = client1.post(
                    "/simulations",
                    json={
                        "seed": 42,
                        "years": 200,
                        "target_ticks_per_sec": 20.0,
                        "checkpoint_interval": 50,
                        "max_checkpoints": 5,
                        "auto_start": False,
                    },
                )
                self.assertEqual(create_resp.status_code, 201, create_resp.text)
                sid = create_resp.json()["session_id"]

                for _ in range(15):
                    st = client1.post(f"/simulations/{sid}/step")
                    self.assertEqual(st.status_code, 200)

                ckpt_resp = client1.post(f"/simulations/{sid}/checkpoint")
                self.assertEqual(ckpt_resp.status_code, 200, ckpt_resp.text)
                ckpt_body = ckpt_resp.json()["checkpoint"]
                self.assertEqual(ckpt_body["year"], 15)
                self.assertEqual(ckpt_body["reason"], "manual")
                ckpt_id = ckpt_body["checkpoint_id"]

                list_resp = client1.get(f"/simulations/{sid}/checkpoints")
                self.assertEqual(list_resp.status_code, 200)
                self.assertTrue(
                    any(c["checkpoint_id"] == ckpt_id for c in list_resp.json()["checkpoints"])
                )

            # Server instance #2 (fresh process state, same SQLite DB): restore & continue from Year 15!
            with TestClient(create_app(db_path=db_path)) as client2:
                # Session is not loaded in memory yet
                self.assertEqual(client2.get(f"/simulations/{sid}").status_code, 404)

                # Persisted checkpoints are still queryable before restore
                list_resp2 = client2.get(f"/simulations/{sid}/checkpoints")
                self.assertEqual(list_resp2.status_code, 200)
                self.assertGreaterEqual(len(list_resp2.json()["checkpoints"]), 1)

                # Restore session from checkpoint_id
                restore_resp = client2.post(
                    f"/simulations/{sid}/restore",
                    json={"checkpoint_id": ckpt_id, "auto_start": False},
                )
                self.assertEqual(restore_resp.status_code, 200, restore_resp.text)
                restored_body = restore_resp.json()
                self.assertEqual(restored_body["session_id"], sid)
                self.assertEqual(restored_body["status"]["simulation_year"], 15)

                # Step +1 year directly to Year 16 without replaying Years 1..15
                step16 = client2.post(f"/simulations/{sid}/step")
                self.assertEqual(step16.status_code, 200, step16.text)
                self.assertEqual(step16.json()["year"], 16)

                # Resume continuous execution
                res_resp = client2.post(f"/simulations/{sid}/resume")
                self.assertEqual(res_resp.status_code, 200)
                self.assertEqual(res_resp.json()["status"]["state"], "RUNNING")


if __name__ == "__main__":
    unittest.main()

