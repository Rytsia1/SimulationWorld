"""Unit & integration tests for Large World Map & Giant Landmass scaling (up to 240x240)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from simworld.config import (
    GeographyProfile,
    SimulationConfig,
    WorldGenerationConfig,
    WorldSizePreset,
    recommended_max_settlements,
)
from simworld.engine import SimulationEngine
from simworld.maritime import naval_reach
from simworld.models import Biome
from simworld.persistence import SessionStore
from simworld.world_map import generate_world_map


class LargeWorldMapConfigTests(unittest.TestCase):
    def test_presets_custom_dimensions_and_settlement_scaling(self) -> None:
        self.assertEqual(WorldSizePreset.STANDARD.dimensions, (60, 60))
        self.assertEqual(WorldSizePreset.HUGE.dimensions, (120, 120))
        self.assertEqual(WorldSizePreset.CONTINENTAL.dimensions, (180, 180))
        self.assertEqual(WorldSizePreset.COLOSSAL.dimensions, (240, 240))

        # Custom non-square atlas + upper/lower clamping
        g_custom = WorldGenerationConfig(
            world_size=WorldSizePreset.CUSTOM,
            custom_width=240,
            custom_height=140,
            geography_profile=GeographyProfile.SUPERCONTINENT,
        )
        self.assertEqual((g_custom.map_width, g_custom.map_height), (240, 140))
        self.assertEqual(g_custom.geography_profile, GeographyProfile.SUPERCONTINENT)

        g_clamped = WorldGenerationConfig(
            world_size=WorldSizePreset.CUSTOM,
            custom_width=999,
            custom_height=10,
        )
        self.assertEqual((g_clamped.map_width, g_clamped.map_height), (240, 48))

        # Settlement scaling preserves 20 at 60x60 and grows smoothly to ~57 at 240x240
        self.assertEqual(recommended_max_settlements(60, 60, 1.0), 20)
        self.assertGreater(recommended_max_settlements(120, 120, 1.0), 30)
        self.assertGreater(recommended_max_settlements(240, 240, 1.0), 50)
        self.assertLessEqual(recommended_max_settlements(240, 240, 2.0), 80)


class LargeWorldMapGenerationTests(unittest.TestCase):
    def test_240x240_balanced_and_supercontinent_landmasses(self) -> None:
        wm_bal = generate_world_map(seed=42, width=240, height=240, profile="BALANCED")
        self.assertEqual((wm_bal.width, wm_bal.height), (240, 240))
        self.assertEqual(len(wm_bal.tiles), 240 * 240)
        self.assertGreaterEqual(len(wm_bal.continents), 4)
        self.assertGreater(wm_bal.continents[0].tile_count, 10_000)
        self.assertGreaterEqual(len(wm_bal.rivers), 14)
        self.assertGreaterEqual(len(wm_bal.lakes), 10)
        self.assertGreater(len(wm_bal.sea_lanes), 0)
        # No tiny 4-tile noise continents on a 240x240 map
        self.assertTrue(all(c.tile_count >= 40 for c in wm_bal.continents))

        wm_sup = generate_world_map(seed=42, width=240, height=240, profile="SUPERCONTINENT")
        self.assertEqual(len(wm_sup.continents), 2)
        self.assertGreater(wm_sup.continents[0].tile_count, 18_000)
        land_sup = sum(1 for t in wm_sup.tiles if t.biome != Biome.OCEAN)
        self.assertGreater(land_sup / len(wm_sup.tiles), 0.35)

    def test_large_map_simulation_determinism_naval_reach_and_checkpoint(self) -> None:
        cfg_60 = SimulationConfig(seed=42, years=20, map_width=60, map_height=60)
        eng_60 = SimulationEngine(cfg_60)
        eng_60.run()

        cfg_180 = SimulationConfig(
            seed=42,
            years=25,
            map_width=180,
            map_height=140,
            geography_profile="SUPERCONTINENT",
            max_active_settlements=recommended_max_settlements(180, 140),
        )
        eng_a = SimulationEngine(cfg_180)
        res_a = eng_a.run()
        eng_b = SimulationEngine(cfg_180)
        res_b = eng_b.run()

        self.assertEqual(len(res_a.events), len(res_b.events))
        self.assertEqual(res_a.world.map_width, 180)
        self.assertEqual(res_a.world.map_height, 140)

        # Naval reach scales up on larger maps for coastal factions
        coastal_60 = [naval_reach(eng_60.world, f.id) for f in eng_60.world.living_factions()]
        coastal_180 = [naval_reach(eng_a.world, f.id) for f in eng_a.world.living_factions()]
        if any(r > 0 for r in coastal_60) and any(r > 0 for r in coastal_180):
            self.assertGreater(max(coastal_180), max(coastal_60))

        # v2 incremental checkpoint roundtrip on large custom non-square map
        with tempfile.TemporaryDirectory() as tmp:
            store = SessionStore(Path(tmp) / "large_ckpt.db")
            store.save_checkpoint("big1", eng_a, seq=25, reason="manual")
            _info, restored = store.restore_engine("big1")
            self.assertEqual((restored.world.map_width, restored.world.map_height), (180, 140))
            self.assertEqual(len(restored.world.world_map.tiles), 180 * 140)
            t1 = eng_a.step_year()
            t2 = restored.step_year()
            self.assertEqual([e.summary for e in t1.events], [e.summary for e in t2.events])


class LargeWorldMapApiTests(unittest.TestCase):
    def test_api_live_custom_size_and_world_creator_preview(self) -> None:
        try:
            from fastapi.testclient import TestClient
            from simworld.api import create_app
        except ImportError:
            self.skipTest("fastapi / httpx not installed")

        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(db_path=Path(tmp) / "large_api.db")
            with TestClient(app) as client:
                r = client.post(
                    "/simulations",
                    json={
                        "seed": 42,
                        "years": 200,
                        "map_width": 120,
                        "map_height": 96,
                        "geography_profile": "SUPERCONTINENT",
                        "auto_start": False,
                    },
                )
                self.assertEqual(r.status_code, 201, r.text)
                body = r.json()
                self.assertEqual(body["metadata"]["width"], 120)
                self.assertEqual(body["metadata"]["height"], 96)
                sid = body["session_id"]
                client.delete(f"/simulations/{sid}")

                r_prev = client.post(
                    "/worlds/preview",
                    json={
                        "world_seed": 42,
                        "world_size": "CUSTOM",
                        "custom_width": 120,
                        "custom_height": 100,
                        "geography_profile": "SUPERCONTINENT",
                    },
                )
                self.assertEqual(r_prev.status_code, 200, r_prev.text)
                pmap = r_prev.json()["preview"]["map"]
                self.assertEqual((pmap["width"], pmap["height"]), (120, 100))


if __name__ == "__main__":
    unittest.main()
