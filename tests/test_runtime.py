"""Integration tests for SimulationRunner lifecycle, fixed cadence, throughput, and determinism."""

from __future__ import annotations

import json
import time
import unittest

from simworld import (
    RunnerConfig,
    RunnerState,
    SimulationConfig,
    SimulationEngine,
    SimulationRunner,
    measure_max_tick_throughput,
)


class SimulationRunnerTests(unittest.TestCase):
    def test_lifecycle_transitions_and_step_once(self) -> None:
        """Verify IDLE -> step_once -> start -> pause -> step_once -> resume -> stop -> reset."""
        runner = SimulationRunner(
            sim_config=SimulationConfig(seed=42, years=500),
            runner_config=RunnerConfig(target_ticks_per_sec=20.0, capture_snapshot=True),
        )
        try:
            status = runner.get_status()
            self.assertEqual(status.state, RunnerState.IDLE)
            self.assertEqual(status.simulation_year, 0)
            self.assertEqual(status.ticks_completed, 0)

            # Synchronous step_once() while IDLE
            t1 = runner.step_once()
            self.assertEqual(t1.year, 1)
            self.assertIsNotNone(t1.snapshot)
            t2 = runner.step_once()
            self.assertEqual(t2.year, 2)
            self.assertIsNotNone(t2.snapshot)
            self.assertEqual(len(runner.get_buffered_ticks()), 2)
            self.assertEqual(len(runner.get_buffered_ticks(since_year=1)), 1)

            # Start continuous execution
            runner.start()
            self.assertEqual(runner.get_status().state, RunnerState.RUNNING)

            # step_once() must raise while RUNNING
            with self.assertRaises(RuntimeError):
                runner.step_once()

            time.sleep(0.18)
            runner.pause()
            paused_status = runner.get_status()
            self.assertEqual(paused_status.state, RunnerState.PAUSED)
            paused_year = paused_status.simulation_year
            self.assertGreaterEqual(paused_year, 3)

            # While paused, year must not advance on its own
            time.sleep(0.12)
            self.assertEqual(runner.get_status().simulation_year, paused_year)

            # step_once() works cleanly while PAUSED
            t_paused = runner.step_once()
            self.assertEqual(t_paused.year, paused_year + 1)

            # Resume advances again
            runner.resume()
            self.assertEqual(runner.get_status().state, RunnerState.RUNNING)
            time.sleep(0.15)
            self.assertGreater(runner.get_status().simulation_year, paused_year + 1)

            # Stop halts worker cleanly
            runner.stop()
            self.assertEqual(runner.get_status().state, RunnerState.STOPPED)

            # Reset clears state, buffer, and optionally updates seed
            runner.reset(seed=99)
            reset_status = runner.get_status()
            self.assertEqual(reset_status.state, RunnerState.IDLE)
            self.assertEqual(reset_status.seed, 99)
            self.assertEqual(reset_status.simulation_year, 0)
            self.assertEqual(reset_status.ticks_completed, 0)
            self.assertEqual(reset_status.buffered_ticks, 0)
            self.assertEqual(runner.get_buffered_ticks(), [])
        finally:
            runner.stop()

    def test_fixed_cadence_independent_of_animation_speed(self) -> None:
        """Changing simulated frontend animation speed (1x vs 20x) must not alter backend tick cadence."""
        target_tps = 20.0  # 50 ms per yearly tick
        trial_duration = 0.45
        observed_ticks: dict[int, int] = {}

        for animation_speed in (1, 4, 16, 20):
            runner = SimulationRunner(
                sim_config=SimulationConfig(seed=42, years=1000),
                runner_config=RunnerConfig(target_ticks_per_sec=target_tps, capture_snapshot=True),
            )
            try:
                display_year = 0.0
                runner.start()
                t_start = time.perf_counter()
                last_poll = t_start

                while time.perf_counter() - t_start < trial_duration:
                    time.sleep(0.025)
                    now = time.perf_counter()
                    dt = now - last_poll
                    last_poll = now

                    status = runner.get_status()
                    sim_year = status.simulation_year
                    # Frontend advances displayYear by animation_speed, strictly clamped at simulationYear
                    display_year = min(float(sim_year), display_year + dt * animation_speed)
                    self.assertLessEqual(display_year, float(sim_year))
                    self.assertEqual(status.target_ticks_per_sec, target_tps)

                runner.stop()
                final_status = runner.get_status()
                observed_ticks[animation_speed] = final_status.ticks_completed
            finally:
                runner.stop()

        # At 20 ticks/sec over 0.45s, expected is ~9 ticks (allow wide OS scheduler jitter 5..14)
        for speed, count in observed_ticks.items():
            self.assertGreaterEqual(count, 5, f"Too few ticks at animation_speed={speed}x: {count}")
            self.assertLessEqual(count, 14, f"Too many ticks at animation_speed={speed}x: {count}")

        # Backend cadence spread between 1x and 20x animation speed must stay tightly bounded
        spread = max(observed_ticks.values()) - min(observed_ticks.values())
        self.assertLessEqual(
            spread,
            4,
            f"Backend cadence drifted across animation speeds: {observed_ticks}",
        )

    def test_runtime_status_overrun_detection_and_throughput_benchmark(self) -> None:
        """Verify RuntimeStatus JSON serialization, overrun detection, and CPU throughput benchmark."""
        # Impossible cadence (100,000 ticks/sec) forces CPU overrun detection
        runner = SimulationRunner(
            sim_config=SimulationConfig(seed=7, years=15),
            runner_config=RunnerConfig(target_ticks_per_sec=100_000.0, capture_snapshot=True),
        )
        try:
            runner.start()
            deadline = time.perf_counter() + 5.0
            while runner.get_status().state != RunnerState.COMPLETED and time.perf_counter() < deadline:
                time.sleep(0.01)

            status = runner.get_status()
            self.assertEqual(status.state, RunnerState.COMPLETED)
            self.assertEqual(status.ticks_completed, 15)
            self.assertGreater(status.overrun_ticks, 0)
            self.assertTrue(status.cadence_lagging)
            self.assertGreater(status.avg_ticks_per_sec, 0.0)
            self.assertGreater(status.avg_tick_ms, 0.0)

            payload = status.to_dict()
            encoded = json.dumps(payload)
            decoded = json.loads(encoded)
            self.assertEqual(decoded["state"], "COMPLETED")
            self.assertEqual(decoded["ticks_completed"], 15)
        finally:
            runner.stop()

        # Verify unthrottled throughput benchmark helper
        bench = measure_max_tick_throughput(seed=42, years=100, capture_snapshot=True)
        self.assertEqual(bench["years_processed"], 100.0)
        self.assertGreater(bench["ticks_per_sec"], 10.0)
        self.assertGreater(bench["avg_tick_ms"], 0.0)

    def test_runner_determinism_matches_engine_run(self) -> None:
        """Running 100 years via SimulationRunner must match SimulationEngine.run() identically."""
        cfg = SimulationConfig(seed=42, years=100, snapshot_interval=10)
        expected = SimulationEngine(cfg).run()

        runner = SimulationRunner(
            sim_config=cfg,
            runner_config=RunnerConfig(
                target_ticks_per_sec=10_000.0,
                capture_snapshot=None,  # Match SimulationConfig.snapshot_interval
                buffer_size=128,
            ),
        )
        try:
            runner.start()
            deadline = time.perf_counter() + 10.0
            while runner.get_status().state != RunnerState.COMPLETED and time.perf_counter() < deadline:
                time.sleep(0.01)

            self.assertEqual(runner.get_status().state, RunnerState.COMPLETED)
            actual = runner.finalize()
        finally:
            runner.stop()

        self.assertEqual(actual.years_simulated, expected.years_simulated)
        self.assertEqual(actual.outcome, expected.outcome)
        self.assertEqual(actual.world.total_population(), expected.world.total_population())
        self.assertEqual(len(actual.events), len(expected.events))
        self.assertEqual(actual.snapshots, expected.snapshots)
        self.assertEqual(actual.settlement_snapshots, expected.settlement_snapshots)

        actual_stats = {k: v for k, v in actual.stats.items() if k != "elapsed_seconds"}
        expected_stats = {k: v for k, v in expected.stats.items() if k != "elapsed_seconds"}
        self.assertEqual(actual_stats, expected_stats)


if __name__ == "__main__":
    unittest.main()
