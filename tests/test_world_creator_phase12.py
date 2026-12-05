"""Phase 12 (Steps 12.1, 12.2, 12.4, 12.5) tests: World Generation Interface, Preview,
6-Category Quality Control Validation Report, Saved Initial World State, REST API & CLI."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from simworld.api import create_app
from simworld.cli import main as cli_main
from simworld.config import GeographyProfile, WorldGenerationConfig, WorldSizePreset
from simworld.models import DeityState, LegendaryArtifact
from simworld.persistence import SessionStore
from simworld.world_creator import (
    ALL_QUALITY_CATEGORIES,
    build_configured_engine,
    build_world_preview,
    generate_preview_and_validate,
    save_validated_world,
    validate_generated_world,
)


class Phase12WorldCreatorTests(unittest.TestCase):
    def test_step_12_1_eight_parameter_config_changes_world_deterministically(self) -> None:
        cfg_std = WorldGenerationConfig(
            world_seed=42,
            world_size=WorldSizePreset.STANDARD,
            geography_profile=GeographyProfile.BALANCED,
            population_density=1.0,
            magical_prevalence=1.0,
            ancient_civ_density=1.0,
        )
        cfg_large = WorldGenerationConfig(
            world_seed=42,
            world_size=WorldSizePreset.LARGE,
            geography_profile=GeographyProfile.VERDANT,
            civilization_density=1.5,
            population_density=1.8,
            magical_prevalence=1.6,
            ancient_civ_density=0.4,
            cultural_diversity=1.5,
        )

        eng_std = build_configured_engine(cfg_std)
        eng_large = build_configured_engine(cfg_large)

        self.assertEqual((eng_std.world.map_width, eng_std.world.map_height), (60, 60))
        self.assertEqual((eng_large.world.map_width, eng_large.world.map_height), (80, 80))
        self.assertGreater(eng_large.world.total_population(), eng_std.world.total_population())
        self.assertLess(len(eng_large.world.ancient_settlements), len(eng_std.world.ancient_settlements))

        # Determinism check
        eng_large_2 = build_configured_engine(cfg_large)
        self.assertEqual(eng_large.world.total_population(), eng_large_2.world.total_population())
        self.assertEqual(len(eng_large.world.dungeons), len(eng_large_2.world.dungeons))

    def test_step_12_2_world_preview_contains_map_biomes_settlements_civs_and_geo_features(self) -> None:
        cfg = WorldGenerationConfig(world_seed=42, world_size=WorldSizePreset.COMPACT)
        eng, preview, report = generate_preview_and_validate(cfg)

        self.assertTrue(report.valid, [i.message for i in report.issues])
        self.assertEqual(preview["map"]["width"], 48)
        self.assertEqual(preview["map"]["height"], 48)
        self.assertIsNotNone(preview["map"]["biomeGrid"])
        self.assertGreater(len(preview["map"]["biomeCounts"]), 0)
        self.assertGreater(len(preview["settlements"]), 0)
        self.assertGreater(len(preview["civilizations"]), 0)
        gf = preview["geographicalFeatures"]
        self.assertIn("rivers", gf)
        self.assertIn("lakes", gf)
        self.assertIn("watersheds", gf)
        self.assertIn("canonPins", gf)

    def test_step_12_4_six_category_quality_control_detects_all_fault_classes(self) -> None:
        cfg = WorldGenerationConfig(world_seed=42)
        eng = build_configured_engine(cfg)
        clean = validate_generated_world(eng)
        self.assertTrue(clean.valid, [i.message for i in clean.issues])
        self.assertEqual(set(clean.category_counts.keys()), set(ALL_QUALITY_CATEGORIES))

        # Inject 1 fault into each of the 6 categories
        w = eng.world
        # 1. Canon violation: unauthorized deity
        w.pantheon["CHAOS_BAD"] = DeityState(
            id="CHAOS_BAD", name="BadGod", epithet="X", domain="CHAOS",
            alignment="EVIL", preferred_races=(), orthodox_sect="None", passive_modifiers={}
        )
        # 2. Invalid geographical placement: out of bounds
        s0 = w.living_settlements()[0]
        s0.x = -5.0
        # 3. Broken relationship: missing ruler
        s0.ruler_id = 999999
        # 4. Missing dependency: missing culture
        s0.culture_id = "missing_cul"
        # 5. Duplicate entity: duplicate settlement name
        s1 = w.living_settlements()[1]
        s1.name = s0.name
        # 6. Invalid historical reference: pre-creation artifact event
        art0 = next(iter(w.artifacts.values()))
        art0.history.append({"year": art0.origin_year - 100, "event": "LOOTED", "race": "Human", "detail": "Bad"})

        bad = validate_generated_world(eng)
        self.assertFalse(bad.valid)
        self.assertGreaterEqual(bad.error_count, 6)
        for cat in ALL_QUALITY_CATEGORIES:
            self.assertGreater(bad.category_counts[cat], 0, f"Category '{cat}' did not catch injected fault")

        # Strict Save Gate must block saving invalid world
        with tempfile.TemporaryDirectory() as td:
            store = SessionStore(Path(td) / "qc.db")
            with self.assertRaises(ValueError):
                save_validated_world(store, eng, cfg)

    def test_step_12_5_rest_api_preview_save_and_launch_live_simulation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "worlds_api.db"
            app = create_app(db_path=db_path)
            with TestClient(app) as client:
                payload = {
                    "name": "Phase12 Test World",
                    "world_seed": 42,
                    "world_size": "STANDARD",
                    "geography_profile": "VERDANT",
                    "civilization_density": 1.0,
                    "population_density": 1.2,
                    "magical_prevalence": 1.3,
                    "ancient_civ_density": 1.0,
                    "cultural_diversity": 1.2,
                }
                r_prev = client.post("/worlds/preview", json=payload)
                self.assertEqual(r_prev.status_code, 200)
                body_prev = r_prev.json()
                self.assertTrue(body_prev["validation"]["valid"])
                self.assertGreater(len(body_prev["preview"]["settlements"]), 0)

                r_save = client.post("/worlds/save", json=payload)
                self.assertEqual(r_save.status_code, 201)
                saved = r_save.json()
                world_id = saved["world_id"]

                r_list = client.get("/worlds")
                self.assertEqual(r_list.status_code, 200)
                self.assertTrue(any(w["world_id"] == world_id for w in r_list.json()["worlds"]))

                # Launch Live Simulation from saved validated initial world state
                r_start = client.post(
                    f"/worlds/{world_id}/start",
                    json={"target_ticks_per_sec": 20.0, "auto_start": False},
                )
                self.assertEqual(r_start.status_code, 201, r_start.text)
                sess = r_start.json()
                sid = sess["session_id"]
                self.assertTrue(sid)

                # Step 1 tick on the launched session to confirm live worker works cleanly
                r_step = client.post(f"/simulations/{sid}/step")
                self.assertEqual(r_step.status_code, 200)
                client.delete(f"/simulations/{sid}")

    def test_cli_generate_preview_validate_and_save(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "cli_gen.db"
            rc = cli_main([
                "generate",
                "--seed", "42",
                "--world-size", "COMPACT",
                "--geography-profile", "HIGHLAND",
                "--pop-density", "1.3",
                "--magic-prevalence", "1.2",
                "--name", "CLI Highland Realm",
                "--save-db", str(db_path),
            ])
            self.assertEqual(rc, 0)
            store = SessionStore(db_path)
            saved_list = store.list_generated_worlds()
            self.assertEqual(len(saved_list), 1)
            self.assertEqual(saved_list[0]["name"], "CLI Highland Realm")


if __name__ == "__main__":
    unittest.main()
