"""Phase 8 QA tests: WebSocket micro-batching, 2,000-year long-running stability, and crash recovery."""

from __future__ import annotations

from pathlib import Path
import tempfile
import time
import unittest

from fastapi.testclient import TestClient

from simworld import (
    SessionStore,
    SimulationConfig,
    SimulationEngine,
    UpdateBuffer,
    WorldUpdateBuilder,
    apply_update_to_frame,
)
from simworld.api import create_app


class StabilityAndQaTests(unittest.TestCase):
    def test_websocket_catchup_batching_preserves_sequence(self) -> None:
        """8.3: Catching up 35 missed ticks must use update_batch frames while preserving exact seq 1..35."""
        with TestClient(create_app()) as client:
            resp = client.post(
                "/simulations",
                json={
                    "seed": 42,
                    "years": 200,
                    "target_ticks_per_sec": 20.0,
                    "full_snapshot_interval": 10,
                    "buffer_size": 128,
                    "auto_start": False,
                },
            )
            self.assertEqual(resp.status_code, 201)
            sid = resp.json()["session_id"]

            for _ in range(35):
                st = client.post(f"/simulations/{sid}/step")
                self.assertEqual(st.status_code, 200)

            # Wait for async pump to ingest all 35 updates into UpdateBuffer
            deadline = time.perf_counter() + 3.0
            while time.perf_counter() < deadline:
                if client.get(f"/simulations/{sid}").json()["status"].get("latest_seq", 0) >= 35:
                    break
                time.sleep(0.02)

            ws_frames = 0
            seqs: list[int] = []
            saw_batch_frame = False

            with client.websocket_connect(f"/ws/simulations/{sid}?last_seq=0") as ws:
                init_msg = ws.receive_json()
                self.assertEqual(init_msg["type"], "init")

                while len(seqs) < 35:
                    msg = ws.receive_json()
                    ws_frames += 1
                    if msg["type"] == "update_batch":
                        saw_batch_frame = True
                        for u in msg["updates"]:
                            seqs.append(u["seq"])
                    elif msg["type"] == "update":
                        seqs.append(msg["update"]["seq"])

            self.assertTrue(saw_batch_frame, "Expected catch-up to be delivered via update_batch frames")
            self.assertLessEqual(ws_frames, 3, f"Expected <=3 batched WS frames for 35 updates, got {ws_frames}")
            self.assertEqual(seqs, list(range(1, 36)))

    def test_long_running_2000_year_streaming_and_bounded_buffer(self) -> None:
        """8.5: Run 2,000 continuous years through WorldUpdateBuilder + UpdateBuffer + SQLite checkpoint."""
        cfg = SimulationConfig(seed=42, years=2000, snapshot_interval=10)
        engine = SimulationEngine(cfg)
        builder = WorldUpdateBuilder(full_snapshot_interval=10)
        buf = UpdateBuffer(max_updates=256)

        reconstructed = None
        for expected_year in range(1, 2001):
            tick = engine.step_year(capture_snapshot=True)
            update = builder.build_from_tick(tick)
            buf.push(update)
            reconstructed = apply_update_to_frame(reconstructed, update)
            if tick.extinct:
                break

        self.assertEqual(engine.world.year, 2000)
        self.assertEqual(buf.latest_seq, 2000)
        self.assertEqual(len(buf), 256)
        self.assertIsNotNone(reconstructed)
        assert reconstructed is not None
        self.assertEqual(reconstructed["year"], 2000)

        # Verify SQLite checkpoint save & restore cleanly at Year 2,000
        with tempfile.TemporaryDirectory() as tmpdir:
            store = SessionStore(Path(tmpdir) / "long_2000y.db")
            ckpt = store.save_checkpoint("sess-2000y", engine, seq=2000, reason="periodic")
            self.assertEqual(ckpt.year, 2000)
            _, restored = store.restore_engine("sess-2000y")
            self.assertEqual(restored.world.year, 2000)
            self.assertEqual(restored.rng.getstate(), engine.rng.getstate())

    def test_crash_recovery_server_restart_and_browser_reconnect(self) -> None:
        """8.6: Simulate backend restart + browser disconnect, restore from SQLite, and resync over WS."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "crash_recovery.db"

            # Server #1: create session, advance 20 years, browser disconnects at seq=10, server crashes/restarts
            with TestClient(create_app(db_path=db_path)) as client1:
                resp = client1.post(
                    "/simulations",
                    json={
                        "seed": 42,
                        "years": 500,
                        "target_ticks_per_sec": 20.0,
                        "full_snapshot_interval": 10,
                        "buffer_size": 64,
                        "checkpoint_interval": 10,
                        "max_checkpoints": 5,
                        "auto_start": False,
                    },
                )
                self.assertEqual(resp.status_code, 201)
                sid = resp.json()["session_id"]

                for _ in range(20):
                    self.assertEqual(client1.post(f"/simulations/{sid}/step").status_code, 200)

                # Explicit checkpoint at Year 20 (periodic checkpoints also saved at Y10 & Y20)
                ckpt = client1.post(f"/simulations/{sid}/checkpoint")
                self.assertEqual(ckpt.status_code, 200)
                self.assertEqual(ckpt.json()["checkpoint"]["year"], 20)

            # Server #2 (fresh process after crash/restart): restore session and reconnect browser with stale last_seq=5
            with TestClient(create_app(db_path=db_path)) as client2:
                restored = client2.post(
                    f"/simulations/{sid}/restore",
                    json={"auto_start": False},
                )
                self.assertEqual(restored.status_code, 200, restored.text)
                self.assertEqual(restored.json()["status"]["simulation_year"], 20)

                # Advance 1 year after restore -> emits seq 21 as a full keyframe!
                step21 = client2.post(f"/simulations/{sid}/step")
                self.assertEqual(step21.status_code, 200)
                self.assertEqual(step21.json()["year"], 21)

                deadline = time.perf_counter() + 3.0
                while time.perf_counter() < deadline:
                    if client2.get(f"/simulations/{sid}").json()["status"].get("latest_seq", 0) >= 21:
                        break
                    time.sleep(0.02)

                # Browser reconnects with stale last_seq=5 -> receives resync + full snapshot at seq 21!
                with client2.websocket_connect(f"/ws/simulations/{sid}?last_seq=5") as ws:
                    init_msg = ws.receive_json()
                    self.assertEqual(init_msg["type"], "init")

                    resync_msg = ws.receive_json()
                    self.assertEqual(resync_msg["type"], "resync")

                    upd_msg = ws.receive_json()
                    self.assertIn(upd_msg["type"], ("update", "update_batch"))
                    first_u = (
                        upd_msg["updates"][0]
                        if upd_msg["type"] == "update_batch"
                        else upd_msg["update"]
                    )
                    self.assertEqual(first_u["kind"], "snapshot")
                    self.assertEqual(first_u["year"], 21)
                    self.assertEqual(first_u["seq"], 21)


if __name__ == "__main__":
    unittest.main()
