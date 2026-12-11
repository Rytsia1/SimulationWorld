"""Overview payload: shared serializers, web export, and live (runner + REST) parity."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from simworld import RunnerConfig, SimulationConfig, SimulationEngine, SimulationRunner
from simworld.api import create_app
from simworld.overview import build_overview
from simworld.storage import export_web_json

KEYS = {
    "ages",
    "notables",
    "factions",
    "wars",
    "languages",
    "nobleHouses",
    "guilds",
    "arcaneOrders",
    "cultures",
    "pantheon",
    "artifacts",
    "ancientCivilizations",
    "ancientSettlements",
    "institutions",
    "discoveries",
    "memories",
    "consequences",
    "urbanDistricts",
    "planarLords",
    "soulContracts",
    "celestialHosts",
    "infernalPacts",
    "pirateHavens",
    "mercenaryCompanies",
    "greatWonders",
    "worldCouncils",
    "multilateralTreaties",
    "vampireCovens",
    "lycanPacks",
    "hunterOrders",
    "terrainScars",
    "mapLandmarks",
    "rifts",
    "deadMagicZones",
    "leyLines",
    "leyNexuses",
    "wildMagicZones",
}


class OverviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.result = SimulationEngine(SimulationConfig(seed=42, years=120)).run()

    def test_overview_shape_and_no_mutation(self) -> None:
        world = self.result.world
        before = json.dumps(build_overview(world, self.result.events), sort_keys=True, default=str)
        again = build_overview(world, self.result.events)
        self.assertEqual(set(again), KEYS)
        self.assertEqual(before, json.dumps(again, sort_keys=True, default=str))
        self.assertGreater(len(again["factions"]), 0)
        for f in again["factions"]:
            self.assertTrue({"id", "name", "tier", "foundedYear", "alive"} <= set(f))

    def test_web_json_carries_factions_and_wars(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "w.json"
            export_web_json(self.result, path)
            meta = json.loads(path.read_text(encoding="utf-8"))["metadata"]
        self.assertEqual(meta["factions"], build_overview(self.result.world, self.result.events)["factions"])
        self.assertIn("wars", meta)

    def test_runner_overview_live(self) -> None:
        runner = SimulationRunner(
            sim_config=SimulationConfig(seed=42, years=200),
            runner_config=RunnerConfig(target_ticks_per_sec=20.0, capture_snapshot=True),
        )
        try:
            for _ in range(3):
                runner.step_once()
            self.assertEqual(set(runner.get_overview()), KEYS)
        finally:
            runner.stop()

    def test_rest_overview(self) -> None:
        with TestClient(create_app()) as client:
            sid = client.post(
                "/simulations",
                json={"seed": 42, "years": 200, "target_ticks_per_sec": 20.0, "full_snapshot_interval": 10,
                      "buffer_size": 64, "auto_start": False},
            ).json()["session_id"]
            for _ in range(3):
                client.post(f"/simulations/{sid}/step")
            r = client.get(f"/simulations/{sid}/overview")
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(set(r.json()["overview"]), KEYS)
            self.assertEqual(r.json()["year"], 3)
            self.assertEqual(client.get("/simulations/nope/overview").status_code, 404)
            client.delete(f"/simulations/{sid}")


if __name__ == "__main__":
    unittest.main()
