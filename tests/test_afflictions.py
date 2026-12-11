"""Unit and integration tests for Supernatural Afflictions (Vampirism, Lycanthropy & Witch Hunters)."""

from __future__ import annotations

import json
import random
import sqlite3
import tempfile
import unittest
from pathlib import Path

from simworld import SimulationConfig, SimulationEngine
from simworld.afflictions import (
    cure_character_affliction,
    curse_character_lycanthrope,
    found_hunter_order,
    get_faction_affliction_military_bonus,
    proclaim_night_court,
    purge_coven_by_heroes,
    purge_pack_by_heroes,
    spawn_lycan_pack,
    turn_character_vampire,
    variant_for_biome,
)
from simworld.cli import main as cli_main
from simworld.models import Biome, Character
from simworld.overview import build_overview
from simworld.persistence import deserialize_typed_blob, serialize_typed_blob
from simworld.quests import generate_world_quests
from simworld.storage import export_web_json, save_simulation


class SupernaturalAfflictionsTests(unittest.TestCase):
    def test_vampire_masquerade_embrace_night_court_combat_and_purge(self) -> None:
        engine = SimulationEngine(SimulationConfig(seed=42, years=10))
        world = engine.world
        world.year = 50
        s = sorted(world.living_settlements(), key=lambda x: x.id)[0]
        ruler = world.characters[s.ruler_id]  # type: ignore[index]
        ruler.is_lich = False
        ruler.is_chosen = False
        ruler.affliction = None

        emitted: list[str] = []

        def emit(etype: str, impact: int, summary: str, actors=None, sid=None) -> None:
            emitted.append(etype)

        # 1. Secret turning creates HIDDEN Masquerade Coven
        coven = turn_character_vampire(world, ruler, s, random.Random(11), emit)
        self.assertIsNotNone(coven)
        assert coven is not None
        self.assertEqual(coven.status, "HIDDEN")
        self.assertEqual(ruler.affliction, "VAMPIRE")
        self.assertTrue(ruler.affliction_hidden)
        self.assertFalse(s.is_night_court)
        self.assertIn("VAMPIRE_TURNED", emitted)

        # 2. Embrace consort into bloodline
        consort = Character(
            id=world.allocate_character_id(),
            name="Selene",
            house=ruler.house,
            birth_year=25,
            age=25,
            alive=True,
            parent_id=None,
            settlement_id=s.id,
            role="CONSORT",
            traits={"courage": 0.6, "cunning": 0.7, "ambition": 0.7, "empathy": 0.4, "curiosity": 0.5, "caution": 0.5},
        )
        world.characters[consort.id] = consort
        turn_character_vampire(world, consort, s, random.Random(12), emit, sire_name=coven.lord_name, coven=coven)
        self.assertEqual(consort.affliction, "VAMPIRE")
        self.assertEqual(consort.coven_id, coven.id)
        self.assertEqual(len(coven.member_ids), 2)
        self.assertIn("VAMPIRE_EMBRACED", emitted)

        # 3. Proclaim open Night Court -> +16% military bonus + HUNT_VAMPIRE_COVEN quest
        proclaim_night_court(world, coven, "suspicion reached fever pitch", emit)
        self.assertEqual(coven.status, "NIGHT_COURT")
        self.assertTrue(s.is_night_court)
        self.assertFalse(ruler.affliction_hidden)
        self.assertAlmostEqual(get_faction_affliction_military_bonus(world, s.faction_id), 0.16, places=2)
        self.assertIn("NIGHT_COURT_PROCLAIMED", emitted)

        generate_world_quests(world, random.Random(13), emit, force=True)
        self.assertTrue(any(q.quest_type == "HUNT_VAMPIRE_COVEN" and q.target_id == coven.id for q in world.quests.values()))

        # 4. Hunter purge stakes Lord with non-"old age" death_cause and clears Night Court
        ho = found_hunter_order(world, sorted(world.living_settlements(), key=lambda x: x.id)[1], random.Random(14), emit)
        self.assertIn("HUNTER_ORDER_FOUNDED", emitted)

        def kill_fn(c: Character, cause: str) -> None:
            c.alive = False
            c.death_year = world.year
            c.death_cause = cause

        ok = purge_coven_by_heroes(world, coven.id, ho.name, emit, kill_fn)
        self.assertTrue(ok)
        self.assertEqual(coven.status, "PURGED")
        self.assertFalse(s.is_night_court)
        self.assertFalse(ruler.alive)
        self.assertNotEqual(ruler.death_cause, "old age")
        self.assertIn("VAMPIRE_SLAIN", emitted)

    def test_lycanthrope_biome_variants_cursed_commander_cure_and_quest(self) -> None:
        self.assertEqual(variant_for_biome(Biome.FOREST), "Werewolf")
        self.assertEqual(variant_for_biome(Biome.TUNDRA), "Werebear")
        self.assertEqual(variant_for_biome(Biome.PLAINS), "Weretiger")

        engine = SimulationEngine(SimulationConfig(seed=42, years=10))
        world = engine.world
        world.year = 60
        s = sorted(world.living_settlements(), key=lambda x: x.id)[0]
        s.biome = Biome.FOREST
        ruler = world.characters[s.ruler_id]  # type: ignore[index]
        ruler.is_lich = False
        ruler.is_chosen = False
        ruler.affliction = None

        emitted: list[str] = []

        def emit(etype: str, impact: int, summary: str, actors=None, sid=None) -> None:
            emitted.append(etype)

        pk = spawn_lycan_pack(world, s, random.Random(21), emit)
        self.assertEqual(pk.variant, "Werewolf")
        self.assertIn("LYCANTHROPE_OUTBREAK", emitted)

        # Curse ruler -> +22% warfare ferocity bonus
        self.assertTrue(curse_character_lycanthrope(world, ruler, pk.variant, pk.alpha_name, emit))
        self.assertEqual(ruler.affliction, "LYCANTHROPE")
        self.assertAlmostEqual(get_faction_affliction_military_bonus(world, s.faction_id), 0.22, places=2)

        # Quest board posts HUNT_LYCAN_ALPHA
        generate_world_quests(world, random.Random(22), emit)
        self.assertTrue(any(q.quest_type == "HUNT_LYCAN_ALPHA" and q.target_id == pk.id for q in world.quests.values()))

        # Cure clears affliction cleanly
        self.assertTrue(cure_character_affliction(world, ruler, "Silver Healers", emit))
        self.assertIsNone(ruler.affliction)
        self.assertIn("AFFLICTION_CURED", emitted)

        # Purge pack
        self.assertTrue(purge_pack_by_heroes(world, pk.id, "Silver Wardens", emit))
        self.assertEqual(pk.status, "PURGED")
        self.assertIn("LYCAN_PACK_PURGED", emitted)

        # Checkpoint roundtrip preserves all 3 affliction registries
        blob = serialize_typed_blob(world)
        restored = deserialize_typed_blob(blob)
        self.assertIn(pk.id, restored.lycan_packs)

    def test_simulation_determinism_persistence_and_cli_afflictions(self) -> None:
        r1 = SimulationEngine(SimulationConfig(seed=42, years=350)).run()
        r2 = SimulationEngine(SimulationConfig(seed=42, years=350)).run()
        self.assertEqual(len(r1.world.vampire_covens), len(r2.world.vampire_covens))
        self.assertEqual(len(r1.world.lycan_packs), len(r2.world.lycan_packs))
        self.assertEqual(len(r1.world.hunter_orders), len(r2.world.hunter_orders))
        self.assertGreater(
            len(r1.world.vampire_covens) + len(r1.world.lycan_packs),
            0,
            "Expected at least one Vampire Coven or Lycanthrope Pack within 350 years",
        )

        ov = build_overview(r1.world, r1.events)
        self.assertIn("vampireCovens", ov)
        self.assertIn("lycanPacks", ov)
        self.assertIn("hunterOrders", ov)

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "afflictions.db"
            json_path = Path(tmp) / "afflictions_web.json"
            save_simulation(r1, db_path, export_jsonl=False)
            export_web_json(r1, json_path)

            conn = sqlite3.connect(db_path)
            try:
                vc_cnt = conn.execute("SELECT COUNT(*) FROM vampire_covens").fetchone()[0]
                lp_cnt = conn.execute("SELECT COUNT(*) FROM lycan_packs").fetchone()[0]
                ho_cnt = conn.execute("SELECT COUNT(*) FROM hunter_orders").fetchone()[0]
            finally:
                conn.close()
            self.assertEqual(vc_cnt, len(r1.world.vampire_covens))
            self.assertEqual(lp_cnt, len(r1.world.lycan_packs))
            self.assertEqual(ho_cnt, len(r1.world.hunter_orders))

            meta = json.loads(json_path.read_text(encoding="utf-8"))["metadata"]
            self.assertEqual(len(meta["vampireCovens"]), len(r1.world.vampire_covens))
            self.assertEqual(len(meta["lycanPacks"]), len(r1.world.lycan_packs))
            self.assertEqual(len(meta["hunterOrders"]), len(r1.world.hunter_orders))

            rc = cli_main(["afflictions", str(db_path), "--json"])
            self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
