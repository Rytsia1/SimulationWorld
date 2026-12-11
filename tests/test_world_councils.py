"""Unit and integration tests for World Councils & Multilateral Summits."""

from __future__ import annotations

import json
import random
import sqlite3
import tempfile
import unittest
from pathlib import Path

from simworld import SimulationConfig, SimulationEngine
from simworld.cli import main as cli_main
from simworld.councils import (
    COUNCIL_CATALOG,
    convene_world_council,
    get_council_weave_regen_bonus,
    get_faction_council_military_bonus,
    get_maritime_league_pirate_reduction,
    is_arcane_restraint_active,
    is_faction_bound_by_arcane_restraint,
    is_faction_rogue_state,
    record_treaty_violation,
    update_world_councils_5y,
)
from simworld.diplomacy import create_faction_for_settlement, get_or_create_relation
from simworld.models import DiplomacyStatus
from simworld.overview import build_overview
from simworld.persistence import deserialize_typed_blob, serialize_typed_blob
from simworld.storage import export_web_json, save_simulation
from simworld.warfare import declare_war
from simworld.worldgen import spawn_character


class WorldCouncilsTests(unittest.TestCase):
    def test_catalog_has_all_6_summit_types(self) -> None:
        self.assertEqual(len(COUNCIL_CATALOG), 6)
        for key in (
            "ANTI_LICH_COALITION",
            "ARCANE_RESTRAINT",
            "CONGRESS_OF_PARTITION",
            "ANTI_FIEND_CRUSADE",
            "MARITIME_LEAGUE",
            "CONTINENTAL_TRADE_ACCORD",
        ):
            self.assertIn(key, COUNCIL_CATALOG)

    def test_arcane_restraint_voting_enforcement_and_rogue_sanctions(self) -> None:
        engine = SimulationEngine(SimulationConfig(seed=42, years=10))
        world = engine.world
        world.year = 60
        world.weave_stability = 42.0
        facs = sorted(world.living_factions(), key=lambda f: f.id)
        self.assertGreaterEqual(len(facs), 3)

        # Make first 3 rulers civic/just (AYE), last ruler Magocratic ARCANE_SUPREMACY (NAY)
        for f in facs[:-1]:
            if f.ruler_id and f.ruler_id in world.characters:
                r = world.characters[f.ruler_id]
                r.personality_traits = ["just", "compassionate", "patient"]
                r.flaws = []
                r.ambition_id = "DYNASTIC_ARCHITECT"
        dissent_fac = facs[-1]
        dissent_fac.government_type = "Magocratic Conclave"
        if dissent_fac.ruler_id and dissent_fac.ruler_id in world.characters:
            dr = world.characters[dissent_fac.ruler_id]
            dr.personality_traits = ["arrogant", "deceitful", "stubborn"]
            dr.flaws = ["GOD_COMPLEX"]
            dr.ambition_id = "ARCANE_SUPREMACY"

        emitted: list[str] = []

        def emit(etype: str, impact: int, summary: str, actors=None, sid=None) -> None:
            emitted.append(etype)

        council, treaty = convene_world_council(
            world,
            "ARCANE_RESTRAINT",
            "critical Weave instability",
            random.Random(17),
            emit,
        )
        self.assertIsNotNone(council)
        self.assertIsNotNone(treaty)
        assert council is not None and treaty is not None
        self.assertTrue(council.passed)
        self.assertIn(dissent_fac.name, council.nays)
        self.assertTrue(is_arcane_restraint_active(world))
        self.assertGreater(get_council_weave_regen_bonus(world), 0.30)

        # A signatory is bound by Arcane Restraint
        sig_fid = treaty.signatory_faction_ids[0]
        other_sig_fid = treaty.signatory_faction_ids[1]
        self.assertTrue(is_faction_bound_by_arcane_restraint(world, sig_fid))

        # Violating the treaty brands the realm as a Rogue / Pariah State and triggers mass embargoes!
        record_treaty_violation(world, sig_fid, "ARCANE_RESTRAINT", "forbidden ritual", emit)
        self.assertTrue(is_faction_rogue_state(world, sig_fid))
        self.assertFalse(is_faction_bound_by_arcane_restraint(world, sig_fid))
        rel = get_or_create_relation(world, other_sig_fid, sig_fid)
        self.assertTrue(rel.embargo)
        self.assertGreater(
            get_faction_council_military_bonus(world, other_sig_fid, sig_fid),
            0.14,
        )
        self.assertIn("TREATY_VIOLATED", emitted)

        # Checkpoint round-trip preserves WorldCouncil & MultilateralTreaty state
        blob = serialize_typed_blob(world)
        restored = deserialize_typed_blob(blob)
        self.assertIn(council.id, restored.world_councils)
        self.assertIn(treaty.id, restored.multilateral_treaties)
        self.assertEqual(restored.multilateral_treaties[treaty.id].violator_faction_ids, [sig_fid])

    def test_congress_of_partition_liberates_buffer_state_and_enforces_truce(self) -> None:
        engine = SimulationEngine(SimulationConfig(seed=42, years=10))
        world = engine.world
        world.year = 80
        living_s = sorted(world.living_settlements(), key=lambda s: s.id)
        facs = sorted(world.living_factions(), key=lambda f: f.id)
        self.assertGreaterEqual(len(living_s), 6)
        self.assertGreaterEqual(len(facs), 4)

        # Give faction 0 four cities so it qualifies as overextended hegemon
        heg = facs[0]
        for st in living_s[:4]:
            st.faction_id = heg.id
        heg.capital_settlement_id = living_s[0].id
        # Ensure remaining factions each have a living city and cooperative rulers
        for idx, f in enumerate(facs[1:4]):
            if idx + 4 < len(living_s):
                living_s[idx + 4].faction_id = f.id
                f.capital_settlement_id = living_s[idx + 4].id
            if f.ruler_id and f.ruler_id in world.characters:
                r = world.characters[f.ruler_id]
                r.personality_traits = ["just", "forgiving", "calm"]
                r.flaws = []
                r.ambition_id = None

        emitted: list[str] = []

        def emit(etype: str, impact: int, summary: str, actors=None, sid=None) -> None:
            emitted.append(etype)

        prev_fac_count = len(world.factions)
        council, treaty = convene_world_council(
            world,
            "CONGRESS_OF_PARTITION",
            "post-war continental settlement",
            random.Random(23),
            emit,
            declare_war_fn=declare_war,
            spawn_char_fn=spawn_character,
            create_faction_fn=create_faction_for_settlement,
        )
        self.assertIsNotNone(treaty)
        assert treaty is not None
        self.assertIn("PARTITION_STATE_LIBERATED", emitted)
        self.assertGreater(len(world.factions), prev_fac_count)
        # Signatories have TRUCE
        s0, s1 = treaty.signatory_faction_ids[0], treaty.signatory_faction_ids[1]
        self.assertEqual(get_or_create_relation(world, s0, s1).status, DiplomacyStatus.TRUCE)

        # Attacking a fellow signatory of Congress of Partition triggers TREATY_VIOLATED!
        declare_war(world, world.factions[s0], world.factions[s1], "territorial_conquest", random.Random(5), emit)
        self.assertTrue(is_faction_rogue_state(world, s0))

    def test_maritime_league_and_simulation_persistence_cli_roundtrip(self) -> None:
        r1 = SimulationEngine(SimulationConfig(seed=42, years=350)).run()
        r2 = SimulationEngine(SimulationConfig(seed=42, years=350)).run()
        self.assertEqual(len(r1.world.world_councils), len(r2.world.world_councils))
        self.assertGreater(len(r1.world.world_councils), 0, "Expected at least one World Council in 350y run")
        for cid, c1 in r1.world.world_councils.items():
            c2 = r2.world.world_councils[cid]
            self.assertEqual((c1.name, c1.year, c1.passed, c1.ayes), (c2.name, c2.year, c2.passed, c2.ayes))

        # Check Maritime League pirate reduction helper directly
        world = r1.world
        if not any(t.active and t.treaty_type == "MARITIME_LEAGUE" for t in world.multilateral_treaties.values()):
            world.year += 10
            convene_world_council(
                world,
                "MARITIME_LEAGUE",
                "pirate crisis",
                random.Random(99),
                lambda *a, **k: None,
            )
        if any(t.active and t.treaty_type == "MARITIME_LEAGUE" for t in world.multilateral_treaties.values()):
            self.assertAlmostEqual(get_maritime_league_pirate_reduction(world), 0.45, places=2)

        ov = build_overview(r1.world, r1.events)
        self.assertIn("worldCouncils", ov)
        self.assertIn("multilateralTreaties", ov)

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "councils.db"
            json_path = Path(tmp) / "councils_web.json"
            save_simulation(r1, db_path, export_jsonl=False)
            export_web_json(r1, json_path)

            conn = sqlite3.connect(db_path)
            try:
                c_cnt = conn.execute("SELECT COUNT(*) FROM world_councils").fetchone()[0]
                t_cnt = conn.execute("SELECT COUNT(*) FROM multilateral_treaties").fetchone()[0]
            finally:
                conn.close()
            self.assertEqual(c_cnt, len(r1.world.world_councils))
            self.assertEqual(t_cnt, len(r1.world.multilateral_treaties))

            meta = json.loads(json_path.read_text(encoding="utf-8"))["metadata"]
            self.assertEqual(len(meta["worldCouncils"]), len(r1.world.world_councils))
            self.assertEqual(len(meta["multilateralTreaties"]), len(r1.world.multilateral_treaties))

            rc = cli_main(["councils", str(db_path), "--json"])
            self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
