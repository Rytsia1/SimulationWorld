"""End-to-end tests for FastAPI REST endpoints, WebSocket streaming/reconnect, and worker process isolation."""

from __future__ import annotations

import os
import time
import unittest

from fastapi.testclient import TestClient

from simworld.api import create_app


class LiveBackendApiTests(unittest.TestCase):
    def test_rest_lifecycle_and_worker_process_isolation(self) -> None:
        """Verify POST/GET/pause/step/resume/DELETE and confirm worker runs in a separate OS process."""
        with TestClient(create_app()) as client:
            # Create paused session so we can deterministically inspect IDLE -> step -> resume -> pause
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
            self.assertEqual(resp.status_code, 201, resp.text)
            body = resp.json()
            sid = body["session_id"]
            worker_pid = body["worker_pid"]

            # 4.6: Worker MUST run in a separate OS process from the API process
            self.assertIsNotNone(worker_pid)
            self.assertNotEqual(worker_pid, os.getpid())
            self.assertEqual(body["status"]["state"], "IDLE")
            self.assertEqual(body["metadata"]["seed"], 42)
            self.assertGreater(len(body["metadata"]["regions"]), 0)

            # Manual step while IDLE advances exactly 1 year
            step1 = client.post(f"/simulations/{sid}/step")
            self.assertEqual(step1.status_code, 200, step1.text)
            self.assertEqual(step1.json()["year"], 1)

            # GET status reflects Year 1
            get_resp = client.get(f"/simulations/{sid}")
            self.assertEqual(get_resp.status_code, 200)
            self.assertEqual(get_resp.json()["status"]["simulation_year"], 1)

            # Resume starts fixed-cadence background execution
            res_resp = client.post(f"/simulations/{sid}/resume")
            self.assertEqual(res_resp.status_code, 200)
            self.assertEqual(res_resp.json()["status"]["state"], "RUNNING")

            # Manual step while RUNNING must fail with 409 Conflict
            conflict_resp = client.post(f"/simulations/{sid}/step")
            self.assertEqual(conflict_resp.status_code, 409)

            time.sleep(0.20)

            # Pause halts background ticks
            pause_resp = client.post(f"/simulations/{sid}/pause")
            self.assertEqual(pause_resp.status_code, 200)
            self.assertEqual(pause_resp.json()["status"]["state"], "PAUSED")
            paused_year = pause_resp.json()["status"]["simulation_year"]
            self.assertGreaterEqual(paused_year, 2)

            # Manual step works again while PAUSED
            step2 = client.post(f"/simulations/{sid}/step")
            self.assertEqual(step2.status_code, 200)
            self.assertEqual(step2.json()["year"], paused_year + 1)

            # List sessions includes this session
            list_resp = client.get("/simulations")
            self.assertEqual(list_resp.status_code, 200)
            self.assertTrue(any(s["session_id"] == sid for s in list_resp.json()["simulations"]))

            # Delete stops worker process and removes session
            del_resp = client.delete(f"/simulations/{sid}")
            self.assertEqual(del_resp.status_code, 200)
            self.assertTrue(del_resp.json()["deleted"])

            missing = client.get(f"/simulations/{sid}")
            self.assertEqual(missing.status_code, 404)

    def test_websocket_stream_disconnect_persistence_and_incremental_reconnect(self) -> None:
        """Verify initial snapshot, live deltas, session persistence after disconnect, and last_seq catch-up."""
        with TestClient(create_app()) as client:
            resp = client.post(
                "/simulations",
                json={
                    "seed": 42,
                    "years": 500,
                    "target_ticks_per_sec": 25.0,
                    "full_snapshot_interval": 10,
                    "buffer_size": 256,
                    "auto_start": True,
                },
            )
            self.assertEqual(resp.status_code, 201)
            sid = resp.json()["session_id"]

            # Connection #1: connect from last_seq=0, receive init + Year 1 snapshot + 2 deltas
            received_seqs_1: list[int] = []
            with client.websocket_connect(f"/ws/simulations/{sid}?last_seq=0") as ws:
                init_msg = ws.receive_json()
                self.assertEqual(init_msg["type"], "init")
                self.assertEqual(init_msg["session_id"], sid)
                self.assertIn("metadata", init_msg)

                while len(received_seqs_1) < 3:
                    msg = ws.receive_json()
                    batch = (
                        msg["updates"]
                        if msg["type"] == "update_batch"
                        else ([msg["update"]] if msg["type"] == "update" else [])
                    )
                    for u in batch:
                        received_seqs_1.append(u["seq"])
                        if u["seq"] == 1:
                            self.assertEqual(u["kind"], "snapshot")
                            self.assertIsNotNone(u["snapshot"])
                            self.assertTrue(
                                any(ev["event_type"] == "HUMAN_ARRIVAL" for ev in u["events"])
                            )
                        else:
                            self.assertEqual(u["kind"], "delta")
                            self.assertIsNotNone(u["delta"])
                        if len(received_seqs_1) >= 3:
                            break

            self.assertEqual(received_seqs_1, [1, 2, 3])
            last_seen_seq = received_seqs_1[-1]

            # Browser disconnected — wait while simulation continues running in its worker process
            time.sleep(0.25)
            status_after = client.get(f"/simulations/{sid}").json()["status"]
            self.assertGreater(status_after["simulation_year"], last_seen_seq)

            # Connection #2: reconnect with ?last_seq=3 -> must receive missed updates cleanly without gaps
            received_seqs_2: list[int] = []
            with client.websocket_connect(f"/ws/simulations/{sid}?last_seq={last_seen_seq}") as ws:
                init_msg_2 = ws.receive_json()
                self.assertEqual(init_msg_2["type"], "init")

                while len(received_seqs_2) < 3:
                    msg = ws.receive_json()
                    self.assertNotEqual(msg["type"], "resync")
                    if msg["type"] == "update":
                        received_seqs_2.append(msg["update"]["seq"])
                    elif msg["type"] == "update_batch":
                        for u in msg["updates"]:
                            received_seqs_2.append(u["seq"])

            self.assertEqual(received_seqs_2[0], last_seen_seq + 1)
            self.assertEqual(
                received_seqs_2,
                list(range(last_seen_seq + 1, last_seen_seq + 1 + len(received_seqs_2))),
            )

    def test_websocket_out_of_window_resync_and_error_handling(self) -> None:
        """Verify stale last_seq triggers resync + full snapshot keyframe, and missing session sends error."""
        with TestClient(create_app()) as client:
            # Unknown session -> error message over WebSocket
            with client.websocket_connect("/ws/simulations/doesnotexist?last_seq=0") as ws:
                err_msg = ws.receive_json()
                self.assertEqual(err_msg["type"], "error")
                self.assertEqual(err_msg["code"], "SESSION_NOT_FOUND")

            # Small buffer_size=4 so advancing 12 steps evicts seq=1..8
            resp = client.post(
                "/simulations",
                json={
                    "seed": 42,
                    "years": 100,
                    "target_ticks_per_sec": 20.0,
                    "full_snapshot_interval": 10,
                    "buffer_size": 4,
                    "auto_start": False,
                },
            )
            self.assertEqual(resp.status_code, 201)
            sid = resp.json()["session_id"]

            for _ in range(12):
                st = client.post(f"/simulations/{sid}/step")
                self.assertEqual(st.status_code, 200)

            # Allow async pump to drain all 12 updates into the API UpdateBuffer
            deadline = time.perf_counter() + 3.0
            while time.perf_counter() < deadline:
                cur = client.get(f"/simulations/{sid}").json()["status"]
                if cur.get("latest_seq", 0) >= 12:
                    break
                time.sleep(0.02)

            # Reconnect with stale last_seq=1 (evicted from buffer_size=4) -> must receive resync + snapshot
            with client.websocket_connect(f"/ws/simulations/{sid}?last_seq=1") as ws:
                init_msg = ws.receive_json()
                self.assertEqual(init_msg["type"], "init")

                resync_msg = ws.receive_json()
                self.assertEqual(resync_msg["type"], "resync")
                self.assertEqual(resync_msg["reason"], "out_of_window")

                first_update = ws.receive_json()
                self.assertIn(first_update["type"], ("update", "update_batch"))
                first_u = (
                    first_update["updates"][0]
                    if first_update["type"] == "update_batch"
                    else first_update["update"]
                )
                self.assertEqual(first_u["kind"], "snapshot")
                self.assertIsNotNone(first_u["snapshot"])


if __name__ == "__main__":
    unittest.main()
