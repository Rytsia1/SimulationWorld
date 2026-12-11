"""Unit & integration tests for Terrain Mutation & Permanent Map Landmarks."""

from __future__ import annotations

import io
import json
import random
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from simworld.cli import main as cli_main
from simworld.config import SimulationConfig
from simworld.engine import SimulationEngine
from simworld.landmarks import (
    apply_extreme_terrain_mutation,
    get_nearby_landmark_bonuses,
    get_nearest_landmarks,
    update_terrain_scars_5y,
)
from simworld.models import Biome, CelestialHost, GreatWonder
from simworld.persistence import deserialize_typed_blob, serialize_typed_blob
from simworld.storage import export_web_json, save_simulation


class TerrainLandmarksTests(unittest.TestCase):
    def test_year_zero_natural_landmarks_and_determinism(self) -> None:
        eng_a = SimulationEngine(SimulationConfig(seed=42, years=10))
        eng_b = SimulationEngine(SimulationConfig(seed=42, years=10))

        nat_a = [lm for lm in eng_a.world.map_landmarks.values() if lm.origin == "NATURAL"]
        nat_b = [lm for lm in eng_b.world.map_landmarks.values() if lm.origin == "NATURAL"]
        self.assertGreaterEqual(len(nat_a), 4)
        self.assertLessEqual(len(nat_a), 6)
        self.assertEqual(
            [(lm.id, lm.kind, lm.name, lm.x, lm.y) for lm in nat_a],
            [(lm.id, lm.kind, lm.name, lm.x, lm.y) for lm in nat_b],
        )
        # All natural landmarks created at Year 0 on habitable land
        for lm in nat_a:
            self.assertEqual(lm.created_year, 0)
            tile = eng_a.world.world_map.tile_at(lm.x, lm.y)
            self.assertNotEqual(tile.biome, Biome.OCEAN)

    def test_real_maptile_mutations_and_ocean_safety(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=50))
        world = eng.world
        wmap = world.world_map
        assert wmap is not None
        rng = random.Random(101)
        emitted: list[str] = []

        def fake_emit(ev_type: str, impact: int, summary: str, actors=None, sid=None):
            emitted.append(ev_type)

        # Find a coastal tile adjacent to OCEAN to verify OCEAN is never mutated
        coastal_tile = None
        adjacent_ocean = None
        for tile in wmap.tiles:
            if tile.biome in (Biome.PLAINS, Biome.FOREST, Biome.COASTAL) and 2 <= tile.x < wmap.width - 2 and 2 <= tile.y < wmap.height - 2:
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nb = wmap.tile_at(tile.x + dx, tile.y + dy)
                    if nb.biome == Biome.OCEAN:
                        coastal_tile = tile
                        adjacent_ocean = nb
                        break
            if coastal_tile is not None:
                break
        self.assertIsNotNone(coastal_tile)
        self.assertIsNotNone(adjacent_ocean)
        assert coastal_tile is not None and adjacent_ocean is not None

        # 1. ARCANE_CRATER near coastal tile -> land becomes CORRUPTED_WASTELAND, ocean untouched
        prev_mineral = coastal_tile.mineral_richness
        # Put a settlement close by to check ley_flux surge
        st = world.living_settlements()[0]
        st.x = float(coastal_tile.x)
        st.y = float(coastal_tile.y)
        prev_ley = st.ley_flux

        res = apply_extreme_terrain_mutation(
            world,
            "ARCANE_CRATER",
            float(coastal_tile.x),
            float(coastal_tile.y),
            "Test Spellplague detonation.",
            rng,
            fake_emit,
            settlement_name=st.name,
            radius=2.0,
        )
        self.assertIsNotNone(res)
        assert res is not None
        scar_arc, lm_arc = res
        self.assertEqual(coastal_tile.biome, Biome.CORRUPTED_WASTELAND)
        self.assertTrue(coastal_tile.is_danger_zone)
        self.assertGreater(coastal_tile.mineral_richness, prev_mineral)
        self.assertEqual(adjacent_ocean.biome, Biome.OCEAN)  # Ocean untouched!
        self.assertGreater(st.ley_flux, prev_ley)
        self.assertIn("TERRAIN_MUTATED", emitted)
        self.assertIn("LANDMARK_FORGED", emitted)
        self.assertEqual(lm_arc.scar_id, scar_arc.id)

        # Spatial dedupe: same scar type within 4.5 tiles returns None
        dup = apply_extreme_terrain_mutation(
            world,
            "ARCANE_CRATER",
            float(coastal_tile.x) + 1.0,
            float(coastal_tile.y),
            "Duplicate crater.",
            rng,
            fake_emit,
        )
        self.assertIsNone(dup)

        # 2. DRAGONSCAR on FOREST or PLAINS tile -> mutates to VOLCANIC
        forest_tile = next(
            (t for t in wmap.tiles if t.biome in (Biome.FOREST, Biome.PLAINS) and abs(t.x - coastal_tile.x) > 8),
            None,
        )
        self.assertIsNotNone(forest_tile)
        assert forest_tile is not None
        prev_food = forest_tile.base_food_yield
        res_dr = apply_extreme_terrain_mutation(
            world,
            "DRAGONSCAR",
            float(forest_tile.x),
            float(forest_tile.y),
            "Elder Wyrm firestorm.",
            rng,
            fake_emit,
            casualties=650,
            radius=2.0,
        )
        self.assertIsNotNone(res_dr)
        self.assertEqual(forest_tile.biome, Biome.VOLCANIC)
        self.assertLess(forest_tile.base_food_yield, prev_food)

        # 3. BONEFIELD lowers fertility and raises minerals without erasing biome
        plains_tile = next(
            (
                t
                for t in wmap.tiles
                if t.biome == Biome.PLAINS
                and abs(t.x - coastal_tile.x) > 8
                and abs(t.x - forest_tile.x) > 8
            ),
            None,
        )
        self.assertIsNotNone(plains_tile)
        assert plains_tile is not None
        prev_pf = plains_tile.base_food_yield
        prev_pm = plains_tile.mineral_richness
        res_bf = apply_extreme_terrain_mutation(
            world,
            "BONEFIELD",
            float(plains_tile.x),
            float(plains_tile.y),
            "Catastrophic siege battle.",
            rng,
            fake_emit,
            casualties=1800,
            radius=2.0,
        )
        self.assertIsNotNone(res_bf)
        self.assertEqual(plains_tile.biome, Biome.PLAINS)
        self.assertLess(plains_tile.base_food_yield, prev_pf)
        self.assertGreater(plains_tile.mineral_richness, prev_pm)

        # Verify O(1) bonus lookup and nearest landmarks helper
        ley_b, min_b, def_b = get_nearby_landmark_bonuses(world, float(coastal_tile.x), float(coastal_tile.y))
        self.assertGreaterEqual(ley_b, 0.25)
        self.assertGreaterEqual(min_b, 0.30)
        nearest = get_nearest_landmarks(world, float(coastal_tile.x), float(coastal_tile.y), max_dist=5.0)
        self.assertTrue(any(lm.id == lm_arc.id for lm, _ in nearest))

    def test_partial_healing_softens_soil_while_landmark_stays_permanent(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=50))
        world = eng.world
        wmap = world.world_map
        assert wmap is not None
        rng = random.Random(202)

        tile = next(t for t in wmap.tiles if t.biome == Biome.PLAINS)
        res_bf = apply_extreme_terrain_mutation(
            world, "BONEFIELD", float(tile.x), float(tile.y), "Great War battle.", rng, None, radius=1.5
        )
        assert res_bf is not None
        scar_bf, lm_bf = res_bf
        scarred_food = tile.base_food_yield

        # Also create non-healable ARCANE_CRATER elsewhere
        far_tile = next(t for t in wmap.tiles if t.biome == Biome.FOREST and abs(t.x - tile.x) > 10)
        res_ac = apply_extreme_terrain_mutation(
            world, "ARCANE_CRATER", float(far_tile.x), float(far_tile.y), "Spellplague blast.", rng, None, radius=1.5
        )
        assert res_ac is not None
        scar_ac, lm_ac = res_ac

        # Add a completed World-Tree Bastion & active Celestial Host nearby to accelerate healing
        wid = world.allocate_wonder_id()
        world.great_wonders[wid] = GreatWonder(
            id=wid,
            archetype_id="world_tree_bastion",
            name="World-Tree Bastion of Dawn",
            category="NATURE",
            settlement_id=1,
            settlement_name="Test",
            faction_id=1,
            faction_name="Test",
            founder_faction_id=1,
            founder_house="TestHouse",
            x=float(tile.x) + 1.0,
            y=float(tile.y),
            started_year=1,
            completed_year=20,
            status="COMPLETED",
        )
        hid = world.allocate_host_id()
        world.celestial_hosts[hid] = CelestialHost(
            id=hid,
            x=float(tile.x),
            y=float(tile.y) + 1.0,
            descended_year=10,
            expires_year=100,
            strength=80.0,
            active=True,
        )

        # Advance 5y ticks until BONEFIELD heals partially
        healed_total = 0
        for _ in range(10):
            healed_total += update_terrain_scars_5y(world, rng, None)

        self.assertGreaterEqual(healed_total, 1)
        self.assertEqual(scar_bf.healed_fraction, 1.0)
        self.assertGreater(tile.base_food_yield, scarred_food)
        # Non-healable crater stays unhealed
        self.assertEqual(scar_ac.healed_fraction, 0.0)
        # Permanent landmarks remain intact forever
        self.assertIn(lm_bf.id, world.map_landmarks)
        self.assertIn(lm_ac.id, world.map_landmarks)

    def test_persistence_checkpoint_web_json_and_cli_landmarks(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=120))
        result = eng.run()
        world = result.world

        # Ensure at least one history scar exists so all storage paths are exercised
        if not world.terrain_scars and world.world_map is not None:
            tile = next(t for t in world.world_map.tiles if t.habitable)
            apply_extreme_terrain_mutation(
                world,
                "DRAGONSCAR",
                float(tile.x),
                float(tile.y),
                "Synthetic Elder Wyrm burn for persistence verification.",
                random.Random(7),
                None,
                casualties=420,
            )

        # 1. Checkpoint typed-blob roundtrip
        blob = serialize_typed_blob(world)
        restored = deserialize_typed_blob(blob)
        self.assertEqual(len(restored.map_landmarks), len(world.map_landmarks))
        self.assertEqual(len(restored.terrain_scars), len(world.terrain_scars))

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "landmarks.db"
            web_path = Path(tmp) / "landmarks_web.json"
            save_simulation(result, db_path)
            export_web_json(result, web_path)

            # 2. SQLite tables populated
            conn = sqlite3.connect(db_path)
            try:
                lm_rows = conn.execute("SELECT COUNT(*) FROM map_landmarks").fetchone()[0]
                sc_rows = conn.execute("SELECT COUNT(*) FROM terrain_scars").fetchone()[0]
            finally:
                conn.close()
            self.assertEqual(lm_rows, len(world.map_landmarks))
            self.assertEqual(sc_rows, len(world.terrain_scars))

            # 3. Web JSON export contains terrainScars and mapLandmarks
            payload = json.loads(web_path.read_text(encoding="utf-8"))
            meta = payload["metadata"]
            self.assertIn("terrainScars", meta)
            self.assertIn("mapLandmarks", meta)
            self.assertEqual(len(meta["mapLandmarks"]), len(world.map_landmarks))
            self.assertEqual(len(meta["terrainScars"]), len(world.terrain_scars))

            # 4. CLI `simworld landmarks <db> --json` and `--origin NATURAL`
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main(["landmarks", str(db_path), "--json"])
            self.assertEqual(rc, 0)
            cli_data = json.loads(buf.getvalue())
            self.assertEqual(len(cli_data["mapLandmarks"]), len(world.map_landmarks))
            self.assertEqual(len(cli_data["terrainScars"]), len(world.terrain_scars))

            buf_nat = io.StringIO()
            with redirect_stdout(buf_nat):
                rc_nat = cli_main(["landmarks", str(db_path), "--origin", "NATURAL", "--json"])
            self.assertEqual(rc_nat, 0)
            nat_data = json.loads(buf_nat.getvalue())
            self.assertTrue(all(lm["origin"] == "NATURAL" for lm in nat_data["mapLandmarks"]))
            self.assertGreaterEqual(len(nat_data["mapLandmarks"]), 4)


if __name__ == "__main__":
    unittest.main()
