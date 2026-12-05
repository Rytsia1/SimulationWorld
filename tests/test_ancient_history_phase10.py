"""Phase 10 (Steps 10.1-10.5) tests: Ancient History, Profiles, Ruins, Artifacts & Provenance."""

from __future__ import annotations

import json
import random
import tempfile
import unittest
from pathlib import Path

from simworld.ancients import RuinType, validate_ancient_provenance
from simworld.cli import main as cli_main
from simworld.dungeons import delve_living_dungeon
from simworld.engine import SimulationConfig, SimulationEngine
from simworld.models import Biome, LegendaryArtifact, LivingDungeon
from simworld.persistence import deserialize_engine_state, serialize_engine_state
from simworld.storage import (
    export_web_json,
    load_ancient_civilization_profiles,
    load_ancient_settlements,
    load_artifacts,
    load_dungeons,
    save_simulation,
)


class Phase10AncientHistoryTests(unittest.TestCase):
    def test_step_10_1_and_10_2_ancient_settlements_and_seven_pillar_profiles(self) -> None:
        engine = SimulationEngine(SimulationConfig(seed=42, years=10))
        engine.initialize()
        world = engine.world

        # 4 canonical ancient civilizations, each with all 7 profile pillars
        self.assertEqual(len(world.ancient_civilizations), 4)
        required_pillars = (
            "culture",
            "technology",
            "religion",
            "political_system",
            "magical_knowledge",
            "economy",
            "historical_influence",
        )
        for cid, civ in world.ancient_civilizations.items():
            for pillar in required_pillars:
                self.assertTrue(civ.profile.get(pillar), f"{cid} missing pillar {pillar}")
            self.assertTrue(civ.canon_anchor_id)
            self.assertEqual(len(civ.ancient_settlement_ids), 3)
            self.assertEqual(len(civ.ruin_ids), 3)

        # 12 pre-timeline AncientSettlements (Year < 0) linked to valid regions & ruins
        self.assertEqual(len(world.ancient_settlements), 12)
        for aset in world.ancient_settlements.values():
            self.assertLess(aset.founded_year, 0)
            self.assertLess(aset.abandoned_year, 0)
            self.assertLess(aset.founded_year, aset.abandoned_year)
            self.assertGreater(aset.peak_population, 0)
            self.assertIn(aset.ancient_civ_id, world.ancient_civilizations)
            self.assertIn(aset.ruin_dungeon_id, world.dungeons)

    def test_step_10_3_all_five_ancient_ruin_types_and_delve_integration(self) -> None:
        engine = SimulationEngine(SimulationConfig(seed=42, years=10))
        engine.initialize()
        world = engine.world

        # Exactly 4 primordial capitals preserved (backward compatibility) + 8 secondary ancient ruins = 12 total
        primordials = [d for d in world.dungeons.values() if d.is_primordial]
        self.assertEqual(len(primordials), 4)
        self.assertEqual(len(world.dungeons), 12)

        ruin_types = {d.ruin_type for d in world.dungeons.values()}
        for expected in (
            RuinType.ABANDONED_CITY.value,
            RuinType.BURIED_TEMPLE.value,
            RuinType.LOST_LABORATORY.value,
            RuinType.ANCIENT_LIBRARY.value,
            RuinType.UNDERGROUND_COMPLEX.value,
        ):
            self.assertIn(expected, ruin_types, f"Missing RuinType {expected}")

        # Delve a LOST_LABORATORY ruin and confirm ruin_type bonus + outcome field
        lab_ruin = next(d for d in world.dungeons.values() if d.ruin_type == RuinType.LOST_LABORATORY.value)
        delver = world.living_settlements()[0]
        arc_before = delver.arcane_level
        events: list[tuple[str, str]] = []
        outcome = delve_living_dungeon(
            world,
            lab_ruin,
            delver,
            "Expedition of Scholars",
            delver.race,
            random.Random(7),
            lambda et, imp, msg, act, sid: events.append((et, msg)),
        )
        self.assertTrue(outcome["delved"])
        self.assertEqual(outcome["ruin_type"], RuinType.LOST_LABORATORY.value)
        self.assertGreater(delver.arcane_level, arc_before)

    def test_step_10_4_artifact_generation_properties_ownership_and_location(self) -> None:
        engine = SimulationEngine(SimulationConfig(seed=42, years=10))
        engine.initialize()
        world = engine.world

        # 8 pre-timeline ancient artifacts (4 canonical primary + 4 secondary) within canon cap
        self.assertEqual(len(world.artifacts), 8)
        for art in world.artifacts.values():
            self.assertLess(art.origin_year, 0)
            self.assertTrue(art.creator_name)
            self.assertTrue(art.properties)
            self.assertTrue(art.history)
            self.assertTrue(art.ownership_history)
            self.assertTrue(art.current_location)
            self.assertIn(art.origin_ancient_civ_id, world.ancient_civilizations)
            self.assertIn(art.origin_ruin_id, world.dungeons)

    def test_step_10_5_historical_provenance_audit_and_orphan_detection(self) -> None:
        engine = SimulationEngine(SimulationConfig(seed=42, years=250))
        res = engine.run()
        world = res.world

        audit = validate_ancient_provenance(world)
        self.assertTrue(audit["valid"], audit["issues"])
        self.assertEqual(audit["orphan_ruins"], 0)
        self.assertEqual(audit["orphan_artifacts"], 0)
        self.assertTrue(res.stats["ancient_provenance_valid"])

        # Negative test: injecting an orphan ruin and an orphan artifact must be caught
        world.dungeons[9999] = LivingDungeon(
            id=9999,
            name="Unlinked Mystery Ruin",
            origin_settlement_id=0,
            origin_settlement_name="Nowhere",
            origin_race="Unknown",
            biome=Biome.PLAINS,
            region_id=1,
            x=10.0,
            y=10.0,
            created_year=-100,
            fall_cause="unknown",
        )
        world.artifacts[9999] = LegendaryArtifact(
            id=9999,
            name="Orphan Relic",
            archetype="Relic",
            is_cursed=False,
            origin_year=1,
            creator_name="",
            creator_race="Unknown",
            origin_deed="",
            history=[],
        )
        bad_audit = validate_ancient_provenance(world)
        self.assertFalse(bad_audit["valid"])
        self.assertEqual(bad_audit["orphan_ruins"], 1)
        self.assertEqual(bad_audit["orphan_artifacts"], 1)

    def test_full_parity_checkpoint_sqlite_web_json_and_cli(self) -> None:
        engine = SimulationEngine(SimulationConfig(seed=42, years=100))
        res = engine.run()

        # 1. Lossless checkpoint round-trip
        blob = serialize_engine_state(engine.export_state())
        restored = SimulationEngine.from_state(deserialize_engine_state(blob))
        self.assertEqual(len(restored.world.ancient_settlements), len(res.world.ancient_settlements))
        self.assertEqual(len(restored.world.dungeons), len(res.world.dungeons))
        self.assertEqual(len(restored.world.artifacts), len(res.world.artifacts))

        # 2. SQLite + Web JSON + CLI
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "phase10.db"
            web_path = Path(td) / "phase10_web.json"
            save_simulation(res, db_path, export_jsonl=False)
            export_web_json(res, web_path)

            profiles = load_ancient_civilization_profiles(db_path)
            asetts = load_ancient_settlements(db_path)
            arts = load_artifacts(db_path)
            dngs = load_dungeons(db_path)

            self.assertEqual(len(profiles), 4)
            self.assertEqual(len(asetts), 12)
            self.assertEqual(len(arts), len(res.world.artifacts))
            self.assertEqual(len(dngs), len(res.world.dungeons))
            self.assertTrue(all(a.get("properties") for a in arts))
            self.assertTrue(all(a.get("current_location") for a in arts))

            web = json.loads(web_path.read_text(encoding="utf-8"))
            self.assertIn("ancientHistory", web["metadata"])
            self.assertEqual(len(web["metadata"]["ancientHistory"]["ancientSettlements"]), 12)
            self.assertTrue(web["metadata"]["ancientHistory"]["provenanceValid"])

            # Upgraded CLI commands
            self.assertEqual(cli_main(["ancients", str(db_path)]), 0)
            self.assertEqual(cli_main(["ancients", str(db_path), "--json"]), 0)
            self.assertEqual(cli_main(["artifacts", str(db_path)]), 0)
            self.assertEqual(cli_main(["artifacts", str(db_path), "--json"]), 0)


if __name__ == "__main__":
    unittest.main()
