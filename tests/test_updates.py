"""Tests for WorldUpdate (full snapshot vs. compact delta), sequence IDs, UpdateBuffer, and runner integration."""

from __future__ import annotations

import json
import unittest

from simworld import (
    RunnerConfig,
    SimulationConfig,
    SimulationEngine,
    SimulationRunner,
    UpdateBuffer,
    WorldUpdateBuilder,
    apply_update_to_frame,
)
from simworld.updates import serialize_yearly_snapshot


class WorldUpdateAndBufferTests(unittest.TestCase):
    def test_snapshot_and_delta_reconstruction_matches_full_snapshots(self) -> None:
        """50 yearly ticks must emit monotonic seqs, periodic keyframes, smaller deltas, and exact reconstruction."""
        engine = SimulationEngine(SimulationConfig(seed=42, years=50, snapshot_interval=10))
        builder = WorldUpdateBuilder(full_snapshot_interval=10)

        reconstructed: dict[str, object] | None = None
        snapshot_bytes = 0
        snapshot_count = 0
        delta_bytes = 0
        delta_count = 0
        all_update_event_ids: list[int] = []

        for expected_year in range(1, 51):
            tick = engine.step_year(capture_snapshot=True)
            update = builder.build_from_tick(tick)

            # Strictly monotonic sequence ID & year alignment
            self.assertEqual(update.seq, expected_year)
            self.assertEqual(update.year, expected_year)

            # Keyframe cadence: Year 1, multiples of 10, migration years, or extinction
            should_be_keyframe = (
                expected_year == 1
                or expected_year % 10 == 0
                or tick.migration_year
                or tick.extinct
            )
            if should_be_keyframe:
                self.assertEqual(update.kind, "snapshot")
                self.assertIsNotNone(update.snapshot)
                self.assertIsNone(update.delta)
                snapshot_bytes += len(json.dumps(update.to_dict(), separators=(",", ":")))
                snapshot_count += 1
            else:
                self.assertEqual(update.kind, "delta")
                self.assertIsNone(update.snapshot)
                self.assertIsNotNone(update.delta)
                self.assertEqual(update.delta.base_seq, expected_year - 1)
                delta_bytes += len(json.dumps(update.to_dict(), separators=(",", ":")))
                delta_count += 1

            # Reconstructed frame must equal raw full snapshot serialization byte-for-byte
            assert tick.snapshot is not None
            raw_full = serialize_yearly_snapshot(tick.snapshot, tick.settlement_snapshots)
            reconstructed = apply_update_to_frame(reconstructed, update)
            self.assertEqual(reconstructed, raw_full)

            all_update_event_ids.extend(ev["id"] for ev in update.events)

            if tick.extinct:
                break

        # Every single event emitted by the engine (including on delta ticks) must be preserved
        self.assertEqual(all_update_event_ids, [ev.id for ev in engine.events])

        # Average delta payload must be substantially smaller than average full snapshot payload
        self.assertGreater(snapshot_count, 0)
        self.assertGreater(delta_count, 0)
        avg_snapshot_size = snapshot_bytes / snapshot_count
        avg_delta_size = delta_bytes / delta_count
        self.assertLess(
            avg_delta_size,
            avg_snapshot_size * 0.5,
            f"Expected compact deltas (<50% of snapshot), got delta={avg_delta_size:.0f}B vs snap={avg_snapshot_size:.0f}B",
        )

    def test_update_buffer_retention_reconnect_and_runner_integration(self) -> None:
        """Verify bounded retention, in-window incremental catch-up, out-of-window resync, and runner integration."""
        runner = SimulationRunner(
            sim_config=SimulationConfig(seed=42, years=100),
            runner_config=RunnerConfig(
                target_ticks_per_sec=20.0,
                capture_snapshot=True,
                full_snapshot_interval=10,
                buffer_size=12,
            ),
        )
        received_via_listener: list[int] = []
        runner.add_update_listener(lambda u: received_via_listener.append(u.seq))

        try:
            # Step 25 years synchronously so buffer (size=12) evicts oldest updates (seqs 1..13)
            for _ in range(25):
                runner.step_once()

            status = runner.get_status()
            self.assertEqual(status.simulation_year, 25)
            self.assertEqual(status.latest_seq, 25)
            self.assertEqual(status.buffered_updates, 12)
            self.assertEqual(received_via_listener, list(range(1, 26)))

            # 1. In-window incremental catch-up (client at seq=20 -> gets 21..25, no resync)
            updates_inc, resync_inc = runner.get_updates_since(last_seq=20)
            self.assertFalse(resync_inc)
            self.assertEqual([u.seq for u in updates_inc], [21, 22, 23, 24, 25])

            # 2. Already caught up (client at seq=25 -> empty, no resync)
            updates_empty, resync_empty = runner.get_updates_since(last_seq=25)
            self.assertFalse(resync_empty)
            self.assertEqual(updates_empty, [])

            # 3. Client fell behind retention window (client at seq=5 -> resync from keyframe)
            updates_resync, resync_needed = runner.get_updates_since(last_seq=5)
            self.assertTrue(resync_needed)
            self.assertGreater(len(updates_resync), 0)
            self.assertEqual(updates_resync[0].kind, "snapshot")
            self.assertEqual(updates_resync[-1].seq, 25)

            # Replaying resync stream yields the exact latest state
            frame = None
            for u in updates_resync:
                frame = apply_update_to_frame(frame, u)
            latest_snap = runner.get_latest_snapshot_update()
            self.assertIsNotNone(latest_snap)
            assert latest_snap is not None
            self.assertEqual(frame, latest_snap.snapshot)

            # 4. Synthetic fallback when buffer is smaller than full_snapshot_interval (no keyframe in deque)
            tiny_buf = UpdateBuffer(max_updates=3)
            engine = SimulationEngine(SimulationConfig(seed=42, years=15))
            builder = WorldUpdateBuilder(full_snapshot_interval=10)
            for _ in range(15):
                tiny_buf.push(builder.build_from_tick(engine.step_year(capture_snapshot=True)))
            # Deque holds seqs 13, 14, 15 (all deltas); stale client at seq 1 gets synthetic snapshot at seq 15
            fallback_updates, fallback_resync = tiny_buf.get_since(last_seq=1)
            self.assertTrue(fallback_resync)
            self.assertEqual(len(fallback_updates), 1)
            self.assertEqual(fallback_updates[0].kind, "snapshot")
            self.assertEqual(fallback_updates[0].seq, 15)

            # 5. Reset clears sequence counter and update buffer cleanly
            runner.reset(seed=77)
            reset_status = runner.get_status()
            self.assertEqual(reset_status.latest_seq, 0)
            self.assertEqual(reset_status.buffered_updates, 0)
            self.assertIsNone(runner.get_latest_snapshot_update())
        finally:
            runner.stop()


if __name__ == "__main__":
    unittest.main()
