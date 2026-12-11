"""Unit and integration tests for Great Wonders & Multi-Generation Megaprojects."""

from __future__ import annotations

import json
import random
import sqlite3
import tempfile
import unittest
from pathlib import Path

from simworld import SimulationConfig, SimulationEngine
from simworld.cli import main as cli_main
from simworld.diplomacy import get_or_create_relation
from simworld.models import Biome, Character
from simworld.overview import build_overview
from simworld.persistence import deserialize_typed_blob, serialize_typed_blob
from simworld.storage import export_web_json, save_simulation
from simworld.warfare import _pick_frontier_target
from simworld.wonders import (
    WONDER_CATALOG,
    complete_great_wonder,
    get_city_wonder,
    get_faction_wonder_military_bonus,
    get_faction_wonder_target_sids,
    handle_wonder_on_city_destroyed,
    handle_wonder_on_city_sack,
    start_great_wonder,
    update_great_wonders_5y,
)


class GreatWondersTests(unittest.TestCase):
    def test_catalog_has_12_archetypes_including_forbidden(self) -> None:
        self.assertEqual(len(WONDER_CATALOG), 12)
        self.assertIn("grand_cathedral", WONDER_CATALOG)
        self.assertIn("arcane_spire", WONDER_CATALOG)
        self.assertIn("colossus_harbor", WONDER_CATALOG)
        self.assertIn("world_tree_bastion", WONDER_CATALOG)
        self.assertTrue(WONDER_CATALOG["necropolis_ziggurat"].is_forbidden)
        self.assertTrue(WONDER_CATALOG["infernal_gate_monolith"].is_forbidden)

    def test_global_unique_wonder_race_and_lineage(self) -> None:
        engine = SimulationEngine(SimulationConfig(seed=42, years=10))
        world = engine.world
        living = sorted(world.living_settlements(), key=lambda s: s.id)
        self.assertGreaterEqual(len(living), 2)
        city_a, city_b = living[0], living[1]
        # Ensure distinct factions and Town/City eligibility
        self.assertNotEqual(city_a.faction_id, city_b.faction_id)
        for c in (city_a, city_b):
            c.population = 1800
            c.food = 4000.0
            c.urban_tier = "Town"
            c.buildings.add("temple")
            c.faith_level = 75.0

        emitted: list[tuple[str, int, str]] = []

        def emit(etype: str, impact: int, summary: str, actors=None, sid=None) -> None:
            emitted.append((etype, impact, summary))

        wa = start_great_wonder(world, city_a, "grand_cathedral", emit)
        wb = start_great_wonder(world, city_b, "grand_cathedral", emit)
        self.assertIsNotNone(wa)
        self.assertIsNotNone(wb)
        assert wa is not None and wb is not None

        # Simulate a second-generation ruler taking over city_a mid-construction
        new_ruler = Character(
            id=world.allocate_character_id(),
            name="Aurelia",
            house=world.factions[city_a.faction_id].ruling_house,
            birth_year=max(0, world.year - 28),
            age=28,
            alive=True,
            parent_id=city_a.ruler_id,
            settlement_id=city_a.id,
            role="RULER",
            traits={"ambition": 0.85, "courage": 0.7, "cunning": 0.6, "empathy": 0.6, "curiosity": 0.6, "caution": 0.4},
            personality_traits=["diligent", "ambitious", "zealous"],
            ambition_id="DYNASTIC_ARCHITECT",
        )
        world.characters[new_ruler.id] = new_ruler
        city_a.ruler_id = new_ruler.id

        rng = random.Random(101)
        world.year = 5
        update_great_wonders_5y(world, rng, emit)
        self.assertGreater(wa.progress, 0.0)
        self.assertGreaterEqual(wa.generations_span, 2)
        self.assertTrue(any("Aurelia" in b for b in wa.builders))

        # Complete Wonder A -> Wonder B loses Global Unique Race and becomes ABANDONED + grudge
        complete_great_wonder(world, wa, emit)
        self.assertEqual(wa.status, "COMPLETED")
        self.assertIn("grand_cathedral", world.completed_wonder_archetypes)
        self.assertEqual(wb.status, "ABANDONED")
        self.assertGreater(city_a.wonder_defense_bonus, 0.0)
        self.assertGreater(get_faction_wonder_military_bonus(world, city_a.faction_id, vs_fiend=True), 0.10)
        rel = get_or_create_relation(world, city_b.faction_id, city_a.faction_id)
        self.assertGreaterEqual(rel.grudge, 25.0)
        etypes = [e[0] for e in emitted]
        self.assertIn("WONDER_COMPLETED", etypes)
        self.assertIn("WONDER_RACE_LOST", etypes)

        # Cannot start a duplicate completed archetype
        self.assertIsNone(start_great_wonder(world, city_b, "grand_cathedral", emit))

    def test_siege_priority_capture_damage_raze_and_ruin(self) -> None:
        engine = SimulationEngine(SimulationConfig(seed=42, years=10))
        world = engine.world
        living = sorted(world.living_settlements(), key=lambda s: s.id)
        atk_city = living[0]
        def_near = living[1]
        def_wonder = living[2]
        # Assign both defender cities to same faction, put def_near closer than def_wonder
        def_fid = def_near.faction_id
        def_wonder.faction_id = def_fid
        def_near.x, def_near.y = atk_city.x + 6.0, atk_city.y
        def_wonder.x, def_wonder.y = atk_city.x + 10.0, atk_city.y

        emitted: list[str] = []

        def emit(etype: str, impact: int, summary: str, actors=None, sid=None) -> None:
            emitted.append(etype)

        w = start_great_wonder(world, def_wonder, "obsidian_citadel", emit)
        assert w is not None
        complete_great_wonder(world, w, emit)
        full_def = def_wonder.wonder_defense_bonus
        self.assertAlmostEqual(full_def, 2.8, places=2)

        # 1. Siege targeting prioritizes Wonder city over closer normal city!
        target_sids = get_faction_wonder_target_sids(world, def_fid)
        chosen = _pick_frontier_target([atk_city], [def_near, def_wonder], target_sids)
        self.assertEqual(chosen.id, def_wonder.id)

        # 2. Calm conqueror captures Wonder in DAMAGED state (50% defense bonus)
        atk_fac = world.factions[atk_city.faction_id]
        calm_cmd = world.characters[atk_city.ruler_id] if atk_city.ruler_id else None
        if calm_cmd:
            calm_cmd.personality_traits = ["calm", "just", "patient"]
            calm_cmd.flaws = []
        # Use a fixed seed that avoids the 12% raze chance
        handle_wonder_on_city_sack(world, def_wonder, atk_fac, calm_cmd, random.Random(7), emit)
        self.assertEqual(w.status, "DAMAGED")
        self.assertEqual(w.faction_id, atk_fac.id)
        self.assertEqual(w.times_captured, 1)
        self.assertAlmostEqual(def_wonder.wonder_defense_bonus, full_def * 0.5, places=2)
        self.assertIn("WONDER_CAPTURED", emitted)

        # 3. City destruction converts standing/damaged Wonder into permanent Wonder Ruin
        handle_wonder_on_city_destroyed(world, def_wonder, "dragon fire", emit)
        self.assertEqual(w.status, "RUINED")
        self.assertEqual(world.wonders_razed_total, 1)
        self.assertIn("WONDER_RAZED", emitted)

        # 4. Checkpoint round-trip preserves GreatWonder state
        blob = serialize_typed_blob(world)
        restored = deserialize_typed_blob(blob)
        self.assertIn(w.id, restored.great_wonders)
        self.assertEqual(restored.great_wonders[w.id].status, "RUINED")
        self.assertIn("obsidian_citadel", restored.completed_wonder_archetypes)

    def test_simulation_determinism_persistence_and_cli_wonders(self) -> None:
        r1 = SimulationEngine(SimulationConfig(seed=42, years=300)).run()
        r2 = SimulationEngine(SimulationConfig(seed=42, years=300)).run()
        self.assertEqual(len(r1.world.great_wonders), len(r2.world.great_wonders))
        self.assertGreater(len(r1.world.great_wonders), 0, "Expected at least one Great Wonder started within 300 years")
        for wid, w1 in r1.world.great_wonders.items():
            w2 = r2.world.great_wonders[wid]
            self.assertEqual((w1.name, w1.status, w1.progress, w1.generations_span), (w2.name, w2.status, w2.progress, w2.generations_span))

        ov = build_overview(r1.world, r1.events)
        self.assertIn("greatWonders", ov)
        self.assertEqual(len(ov["greatWonders"]), len(r1.world.great_wonders))

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "wonders.db"
            json_path = Path(tmp) / "wonders_web.json"
            save_simulation(r1, db_path, export_jsonl=False)
            export_web_json(r1, json_path)

            conn = sqlite3.connect(db_path)
            try:
                cnt = conn.execute("SELECT COUNT(*) FROM great_wonders").fetchone()[0]
            finally:
                conn.close()
            self.assertEqual(cnt, len(r1.world.great_wonders))

            meta = json.loads(json_path.read_text(encoding="utf-8"))["metadata"]
            self.assertEqual(len(meta["greatWonders"]), len(r1.world.great_wonders))

            rc = cli_main(["wonders", str(db_path), "--json"])
            self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
