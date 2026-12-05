"""Comprehensive tests for Phase 3 Advanced Geography Generation (Steps 3.1 - 3.6)."""

from __future__ import annotations

import json
import tempfile
import unittest
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from simworld.canon import CanonEntityType, extract_geography_pins, load_default_canon
from simworld.cli import main as cli_main
from simworld.config import SimulationConfig
from simworld.engine import SimulationEngine
from simworld.models import Biome
from simworld.persistence import deserialize_engine_state, serialize_engine_state
from simworld.storage import (
    export_web_json,
    load_geography_features,
    load_geography_summary,
    save_simulation,
)
from simworld.world_map import (
    CanonGeographyPin,
    Landform,
    RESOURCE_TYPES,
    generate_world_map,
)


class TestAdvancedGeographyGeneration(unittest.TestCase):
    """Tests covering Elevation, Hydrology, Climate, Ecological Biomes, 9 Resources, and Canon Geography Pins."""

    def test_step_3_1_elevation_and_all_seven_landforms(self) -> None:
        wm = generate_world_map(seed=42, width=60, height=60)
        lf_dist = wm.landform_distribution()
        for lf in Landform:
            self.assertGreater(lf_dist[lf.value], 0, f"Expected landform {lf.value} to be generated")

        for tile in wm.tiles:
            self.assertGreaterEqual(tile.elevation, 0.0)
            self.assertLessEqual(tile.elevation, 1.0)
            if tile.landform == Landform.MOUNTAIN:
                self.assertGreaterEqual(tile.elevation, 0.70)
            elif tile.landform == Landform.OCEAN:
                self.assertEqual(tile.biome, Biome.OCEAN)

    def test_step_3_2_hydrology_downhill_rivers_lakes_watersheds_deltas_aquifers(self) -> None:
        wm = generate_world_map(seed=42, width=60, height=60)
        self.assertGreaterEqual(len(wm.rivers), 3)
        self.assertGreaterEqual(len(wm.lakes), 1)
        self.assertGreaterEqual(len(wm.watersheds), 2)
        self.assertGreaterEqual(len(wm.underground_waters), 1)

        # Every river MUST follow non-increasing downhill elevation from source to mouth
        for river in wm.rivers:
            self.assertGreaterEqual(river.length, 6)
            for i in range(len(river.points) - 1):
                t_cur = wm.tile_at(*river.points[i])
                t_nxt = wm.tile_at(*river.points[i + 1])
                self.assertLessEqual(
                    t_nxt.elevation,
                    t_cur.elevation + 1e-6,
                    f"River {river.name} flowed uphill from {river.points[i]} ({t_cur.elevation}) to {river.points[i+1]} ({t_nxt.elevation})",
                )

        # Every habitable land tile belongs to a watershed
        land_tiles = [t for t in wm.tiles if t.habitable]
        self.assertTrue(all(t.watershed_id is not None for t in land_tiles))

        # Check deltas & underground water springs are flagged on MapTiles
        delta_tiles = [t for t in wm.tiles if t.is_delta]
        if wm.deltas:
            self.assertGreater(len(delta_tiles), 0)
        aq_tiles = [t for t in wm.tiles if t.has_underground_water]
        self.assertGreater(len(aq_tiles), 0)

    def test_step_3_3_and_3_4_climate_gradients_and_ecological_biomes(self) -> None:
        wm1 = generate_world_map(seed=77, width=60, height=60)
        wm2 = generate_world_map(seed=77, width=60, height=60)
        self.assertEqual(wm1.to_compact_dict(), wm2.to_compact_dict())

        # Temperature gradient: equatorial land warmer than polar land
        eq_temps = [t.temperature for t in wm1.tiles if t.habitable and 24 <= t.y <= 36 and t.landform == Landform.PLAIN]
        polar_temps = [t.temperature for t in wm1.tiles if t.habitable and (t.y <= 10 or t.y >= 50)]
        self.assertTrue(eq_temps and polar_temps)
        self.assertGreater(sum(eq_temps) / len(eq_temps), sum(polar_temps) / len(polar_temps))

        # Elevation lapse rate: mountains colder than mid-latitude plains
        mtn_temps = [t.temperature for t in wm1.tiles if t.landform == Landform.MOUNTAIN and t.biome != Biome.VOLCANIC]
        plain_temps = [t.temperature for t in wm1.tiles if t.landform == Landform.PLAIN and 20 <= t.y <= 40]
        if mtn_temps and plain_temps:
            self.assertLess(sum(mtn_temps) / len(mtn_temps), sum(plain_temps) / len(plain_temps))

        # Climate ranges & wind vectors
        for t in wm1.tiles:
            self.assertGreaterEqual(t.rainfall, 0.0)
            self.assertLessEqual(t.rainfall, 1.0)
            self.assertGreaterEqual(t.humidity, 0.0)
            self.assertLessEqual(t.humidity, 1.0)
            self.assertGreaterEqual(t.seasonal_variation, 0.0)
            self.assertLessEqual(t.seasonal_variation, 1.0)
            self.assertGreater(abs(t.wind_dx) + abs(t.wind_dy), 0.5)

        # All canonical habitable biomes + rich sub-biomes present
        bdist = wm1.biome_distribution()
        for req in ("PLAINS", "FOREST", "VOLCANIC", "TUNDRA", "COASTAL", "UNDERGROUND", "OCEAN"):
            self.assertGreater(bdist[req], 0)
        self.assertGreaterEqual(len(wm1.sub_biome_distribution()), 8)

    def test_step_3_5_all_nine_natural_resources_and_geology_coupling(self) -> None:
        wm = generate_world_map(seed=42, width=60, height=60)
        res_sum = wm.resource_summary()
        for rtype in RESOURCE_TYPES:
            self.assertIn(rtype, res_sum)
            self.assertGreater(res_sum[rtype]["tiles"], 0, f"Expected natural resource '{rtype}' to occur on continent")

        # Timber concentrates in forests
        forest_timber = [t.resources.get("timber", 0.0) for t in wm.tiles if t.biome == Biome.FOREST]
        self.assertGreater(sum(forest_timber) / len(forest_timber), 0.55)

        # Rivers/deltas boost fertile soil on plains/coastal tiles
        river_fert = [
            t.resources.get("fertile_soil", 0.0)
            for t in wm.tiles
            if (t.river_id is not None or t.is_delta) and t.biome in (Biome.PLAINS, Biome.COASTAL)
        ]
        if river_fert:
            self.assertGreater(sum(river_fert) / len(river_fert), 0.50)

        # Regions created in SimulationEngine inherit tile landform, sub_biome, climate & resources
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        reg1 = eng.world.regions[1]
        self.assertTrue(reg1.landform)
        self.assertTrue(reg1.sub_biome)
        self.assertGreater(reg1.elevation, 0.0)
        self.assertIn("fertile_soil", reg1.resources)

    def test_step_3_6_canon_geography_pins_locked_and_validated(self) -> None:
        reg = load_default_canon()
        default_pins = extract_geography_pins(reg)
        pin_ids = {p["id"] for p in default_pins}
        self.assertIn("geo:riftfall_shore", pin_ids)
        self.assertIn("geo:dragonspine_ridge", pin_ids)

        # Test custom canon geographic pin via --canon JSON overlay
        custom_canon = {
            "entities": [
                {
                    "id": "geo:frostcrown_citadel",
                    "entity_type": "GEOGRAPHIC_FEATURE",
                    "name": "Frostcrown High Plateau",
                    "immutable": True,
                    "attributes": {
                        "x": 28,
                        "y": 14,
                        "radius": 2,
                        "biome": "TUNDRA",
                        "landform": "PLATEAU",
                        "min_elevation": 0.60,
                        "max_elevation": 0.68,
                        "lock_biome": True,
                        "ensure_resources": {"silver": 0.88, "precious_stones": 0.72},
                    },
                }
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            canon_file = Path(tmp) / "geo_canon.json"
            canon_file.write_text(json.dumps(custom_canon), encoding="utf-8")

            eng = SimulationEngine(SimulationConfig(seed=99, years=5, canon_path=str(canon_file)))
            wm = eng.world.world_map
            assert wm is not None

            # Built-in pins locked at exact coordinates
            shore = wm.tile_at(8, 30)
            self.assertEqual(shore.biome, Biome.COASTAL)
            self.assertEqual(shore.landform, Landform.PLAIN)
            self.assertEqual(shore.canon_feature_id, "geo:riftfall_shore")
            self.assertGreaterEqual(shore.resources.get("fertile_soil", 0.0), 0.72)

            ridge = wm.tile_at(44, 30)
            self.assertEqual(ridge.biome, Biome.VOLCANIC)
            self.assertEqual(ridge.landform, Landform.MOUNTAIN)
            self.assertEqual(ridge.canon_feature_id, "geo:dragonspine_ridge")
            self.assertGreaterEqual(ridge.resources.get("magical_minerals", 0.0), 0.70)

            # Custom pin locked at exact coordinates with ensured resources
            frost = wm.tile_at(28, 14)
            self.assertEqual(frost.biome, Biome.TUNDRA)
            self.assertEqual(frost.landform, Landform.PLATEAU)
            self.assertEqual(frost.canon_feature_id, "geo:frostcrown_citadel")
            self.assertGreaterEqual(frost.resources.get("silver", 0.0), 0.88)
            self.assertGreaterEqual(frost.resources.get("precious_stones", 0.0), 0.72)

            # CanonValidator approves intact world and flags tampered canon tile!
            self.assertTrue(eng.canon_validator.validate_world_state(eng.world).valid)
            frost.biome = Biome.PLAINS
            tampered_res = eng.canon_validator.validate_world_state(eng.world)
            self.assertFalse(tampered_res.valid)
            self.assertTrue(any(v.code == "CANON_GEOGRAPHY_BIOME_VIOLATION" for v in tampered_res.violations))

    def test_checkpoint_sqlite_web_json_and_cli_geography(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=20, snapshot_interval=10))
        eng.initialize()
        for _ in range(10):
            eng.step_year()

        # Lossless checkpoint preserves hydrology, pins, tile climate & resources
        blob = serialize_engine_state(eng.export_state())
        restored = SimulationEngine.from_state(deserialize_engine_state(blob))
        self.assertEqual(len(restored.world.world_map.rivers), len(eng.world.world_map.rivers))
        self.assertEqual(len(restored.world.world_map.lakes), len(eng.world.world_map.lakes))
        self.assertEqual(len(restored.world.world_map.canon_pins), len(eng.world.world_map.canon_pins))
        self.assertEqual(restored.world.world_map.tile_at(8, 30).resources, eng.world.world_map.tile_at(8, 30).resources)

        for _ in range(10):
            eng.step_year()
            restored.step_year()
        res = eng.finalize()
        self.assertEqual(eng.seed_manager.generator_versions["geography"], "2.0.0")

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "phase3_geo.db"
            web_path = Path(tmp) / "phase3_web.json"
            save_simulation(res, db_path, export_jsonl=False)
            export_web_json(res, web_path)

            features = load_geography_features(db_path)
            self.assertGreater(len(features), 5)
            rivers = load_geography_features(db_path, feature_type="RIVER")
            self.assertEqual(len(rivers), len(eng.world.world_map.rivers))
            pins = load_geography_features(db_path, feature_type="CANON_PIN")
            self.assertGreaterEqual(len(pins), 2)

            summary = load_geography_summary(db_path)
            self.assertIn("rows", summary)
            self.assertIn("climateSummary", summary)
            self.assertIn("resourceSummary", summary)

            web_data = json.loads(web_path.read_text(encoding="utf-8"))
            bg = web_data["metadata"]["biomeGrid"]
            self.assertEqual(len(bg["rows"]), 60)
            self.assertIn("rivers", bg)
            self.assertIn("resourceSummary", bg)

            buf = StringIO()
            with patch("sys.stdout", buf):
                rc = cli_main(["geography", str(db_path)])
            self.assertEqual(rc, 0)
            out_text = buf.getvalue()
            self.assertIn("WORLD GEOGRAPHY", out_text)
            self.assertIn("Natural Resources (9 types):", out_text)
            self.assertIn("Riftfall Landing Shore", out_text)


if __name__ == "__main__":
    unittest.main()
