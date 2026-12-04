"""Unit tests verifying determinism, core rules, storage, extractor, and performance."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from simworld.engine import SimulationConfig, SimulationEngine  # noqa: E402
from simworld.extractor import format_chronicle, trace_lineage  # noqa: E402
from simworld.storage import load_events, load_run_meta, save_simulation  # noqa: E402
import visualize  # noqa: E402


class SimulationTests(unittest.TestCase):
    def test_determinism_identical_runs(self) -> None:
        cfg = SimulationConfig(seed=1337, years=600, snapshot_interval=10)
        res1 = SimulationEngine(cfg).run()
        res2 = SimulationEngine(cfg).run()

        self.assertEqual(res1.outcome, res2.outcome)
        self.assertEqual(res1.years_simulated, res2.years_simulated)
        self.assertEqual(res1.world.total_population(), res2.world.total_population())
        self.assertEqual(len(res1.events), len(res2.events))
        self.assertEqual(
            [(e.year, e.event_type, e.impact_score, e.summary) for e in res1.events],
            [(e.year, e.event_type, e.impact_score, e.summary) for e in res2.events],
        )

    def test_dragon_migration_runs_every_60_years(self) -> None:
        res = SimulationEngine(SimulationConfig(seed=42, years=300)).run()
        migration_years = [
            e.year for e in res.events if e.event_type == "DRAGON_MIGRATION"
        ]
        self.assertEqual(migration_years, [60, 120, 180, 240, 300])

    def test_storage_sqlite_and_jsonl_roundtrip_and_visualizer(self) -> None:
        res = SimulationEngine(SimulationConfig(seed=7, years=500, snapshot_interval=10)).run()
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test_run.db"
            saved_db, saved_jsonl = save_simulation(res, db_path, export_jsonl=True)
            self.assertTrue(saved_db.exists())
            self.assertIsNotNone(saved_jsonl)
            assert saved_jsonl is not None
            self.assertTrue(saved_jsonl.exists())

            meta = load_run_meta(saved_db)
            self.assertEqual(meta["seed"], 7)

            major = load_events(saved_db, min_impact=7)
            self.assertTrue(all(e["impact_score"] >= 7 for e in major))

            jsonl_lines = saved_jsonl.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(jsonl_lines), len(res.events))
            first_obj = json.loads(jsonl_lines[0])
            self.assertEqual(first_obj["event_type"], "LANDING_FOUNDED")

            chronicle = format_chronicle(saved_db, min_impact=7)
            self.assertIn("CHRONICLE OF THE DRAGON CONTINENT", chronicle)

            lineage = trace_lineage(saved_db)
            self.assertIn("DYNASTY LINEAGE REPORT", lineage)

            html_out = Path(tmp) / "report.html"
            visualize.render_html_report(saved_db, html_out)
            html_text = html_out.read_text(encoding="utf-8")
            self.assertIn("<svg", html_text)
            self.assertIn("Dragon Continent History", html_text)

    def test_10000_year_performance_budget(self) -> None:
        res = SimulationEngine(SimulationConfig(seed=42, years=10_000, snapshot_interval=10)).run()
        # Strict requirement: under 60 seconds (expected ~1-3s)
        self.assertLess(res.elapsed_seconds, 30.0)
        self.assertGreater(len(res.events), 50)


if __name__ == "__main__":
    unittest.main()
