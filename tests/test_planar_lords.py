"""Tests for Named Planar Lords, Personal Soul Contracts, Planar Hierarchies, Divine Tyranny & Planar Artifacts."""

from __future__ import annotations

import json
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from simworld.config import SimulationConfig
from simworld.engine import SimulationEngine
from simworld.models import AbyssalRift, PersonalSoulContract
from simworld.overview import build_overview
from simworld.persistence import SessionStore
from simworld.planar import (
    _resolve_due_soul_contracts,
    _step_abyssal_chaos,
    _step_celestial_politics,
    _step_nine_hells_politics,
    _step_personal_temptations,
    forge_planar_artifact,
    initialize_planar_lords,
    pick_archangel,
    pick_archdevil,
    pick_demon_lord,
    settle_soul_contract_on_death,
)
from simworld.storage import export_web_json, save_simulation
from simworld.updates import serialize_settlement_snapshot


class TestPlanarLordsAndPolitics(unittest.TestCase):
    def test_18_named_planar_lords_roster_and_determinism(self) -> None:
        e1 = SimulationEngine(SimulationConfig(seed=42, years=10))
        e1.initialize()
        e2 = SimulationEngine(SimulationConfig(seed=42, years=10))
        e2.initialize()

        self.assertEqual(len(e1.world.planar_lords), 18)
        devils = [l for l in e1.world.planar_lords.values() if l.plane == "NINE_HELLS"]
        demons = [l for l in e1.world.planar_lords.values() if l.plane == "THE_ABYSS"]
        angels = [l for l in e1.world.planar_lords.values() if l.plane == "CELESTIAL_REALMS"]

        self.assertEqual(len(devils), 9)
        self.assertEqual(sorted(d.rank_order for d in devils), list(range(1, 10)))
        self.assertEqual(len(demons), 5)
        self.assertEqual(len(angels), 4)
        self.assertEqual(sum(1 for a in angels if a.faction_aspect == "MERCY"), 2)
        self.assertEqual(sum(1 for a in angels if a.faction_aspect == "PURGE"), 2)

        sig1 = [(l.id, l.name, l.epithet, l.faction_aspect, tuple(l.personality_traits), tuple(l.flaws)) for l in e1.world.planar_lords.values()]
        sig2 = [(l.id, l.name, l.epithet, l.faction_aspect, tuple(l.personality_traits), tuple(l.flaws)) for l in e2.world.planar_lords.values()]
        self.assertEqual(sig1, sig2)

    def test_personal_soul_contract_signing_loophole_and_collection(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=20))
        eng.initialize()
        world = eng.world
        home = world.living_settlements()[0]
        ruler = world.characters[home.ruler_id]
        ruler.ambition_id = "USURP_POWER"
        ruler.ambition_status = "ACTIVE"
        ruler.ambition_progress = 20.0
        ruler.planar_mark = None
        ruler.flaws = ["INFERIORITY_COMPLEX"]

        signed = False
        for s_seed in range(1, 120):
            if world.soul_contracts:
                signed = True
                break
            _step_personal_temptations(world, eng._living_char_ids, random.Random(s_seed), eng._emit)
        self.assertTrue(signed or len(world.soul_contracts) > 0)
        sc = next(iter(world.soul_contracts.values()))
        self.assertEqual(sc.status, "ACTIVE")
        bound_char = world.characters[sc.character_id]
        self.assertEqual(bound_char.planar_mark, "SOUL_BOUND")

        # Test Legal Loophole escape
        bound_char.skills["intrigue"] = 98
        bound_char.skills["learning"] = 95
        bound_char.personality_traits = ["deceitful", "patient", "ambitious"]
        sc.loophole_difficulty = 0.25
        escaped = False
        for s_seed in range(1, 40):
            if sc.status == "LOOPHOLE_BROKEN":
                escaped = True
                break
            _resolve_due_soul_contracts(world, random.Random(s_seed), eng._emit, eng._kill_character)
        self.assertTrue(escaped)
        self.assertIsNone(bound_char.planar_mark)

        # Test Soul Collection on mortal death
        devil = pick_archdevil(world, random.Random(1))
        assert devil is not None
        sc2_id = world.allocate_soul_contract_id()
        world.soul_contracts[sc2_id] = PersonalSoulContract(
            id=sc2_id,
            character_id=ruler.id,
            character_name=ruler.name,
            house=ruler.house,
            settlement_id=home.id,
            lord_id=devil.id,
            lord_name=devil.name,
            signed_year=world.year,
            due_year=world.year + 25,
            boon_type="POWER_COUP",
            boon_summary="Instant surge",
            curse_summary="Soul debt",
            status="ACTIVE",
        )
        ruler.planar_mark = "SOUL_BOUND"
        souls_before = devil.souls_claimed
        eng._kill_character(ruler, "slain in duel")
        self.assertEqual(world.soul_contracts[sc2_id].status, "COLLECTED")
        self.assertEqual(devil.souls_claimed, souls_before + 1)

    def test_nine_hells_coup_abyssal_chaos_celestial_tyranny_and_planar_artifacts(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=20))
        eng.initialize()
        world = eng.world
        home = world.living_settlements()[0]

        # 1. Nine Hells Archdevil Coup
        couped = False
        for s_seed in range(1, 200):
            if world.planar_coups_count > 0:
                couped = True
                break
            _step_nine_hells_politics(world, random.Random(s_seed), eng._emit)
        self.assertTrue(couped)

        # 2. Abyssal Turf War & Cambion Warlord with an active rift
        demon = pick_demon_lord(world, random.Random(3))
        assert demon is not None
        rid = world.allocate_rift_id()
        world.abyssal_rifts[rid] = AbyssalRift(
            id=rid, x=int(home.x) + 1, y=int(home.y) + 1, opened_year=world.year,
            strength=450.0, max_strength=450.0, active=True, lord_id=demon.id, lord_name=demon.name,
        )
        for s_seed in range(1, 160):
            _step_abyssal_chaos(world, random.Random(s_seed), eng._emit, eng._spawn_and_register_char)
            if world.cambions_born > 0:
                break
        self.assertGreater(world.cambions_born, 0)

        # 3. Celestial Divine Tyranny & Angelic Sanctuary
        home.zealotry = 65.0
        home.faith_level = 85.0
        world.fiend_threat = 45.0
        for s_seed in range(1, 150):
            _step_celestial_politics(world, random.Random(s_seed), eng._emit)
            if world.divine_tyrannies_count > 0:
                break
        self.assertGreater(world.divine_tyrannies_count, 0)

        # 4. Planar Artifacts across all 3 planes
        angel = pick_archangel(world, random.Random(2))
        a_hell = forge_planar_artifact(world, home, "NINE_HELLS", pick_archdevil(world, random.Random(4)), "in Nine Hells", random.Random(1), eng._emit)
        a_cel = forge_planar_artifact(world, home, "CELESTIAL_REALMS", angel, "in Celestial Descent", random.Random(2), eng._emit)
        self.assertIsNotNone(a_hell)
        self.assertEqual(a_hell.planar_origin, "NINE_HELLS")
        self.assertIsNotNone(a_cel)
        self.assertEqual(a_cel.planar_origin, "CELESTIAL_REALMS")

    def test_persistence_overview_web_json_and_cli_planar_round_trip(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=260))
        res = eng.run()

        ov = build_overview(res.world, res.events)
        self.assertEqual(len(ov["planarLords"]), 18)
        self.assertIn("soulContracts", ov)
        self.assertIn("celestialHosts", ov)
        self.assertIn("infernalPacts", ov)

        ss_dict = serialize_settlement_snapshot(res.settlement_snapshots[-1])
        for k in ("hasInfernalPact", "divineTyranny", "angelicSanctuary", "rulerPlanarMark", "rulerPlanarPatron"):
            self.assertIn(k, ss_dict)

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "planar_test.db"
            json_path = Path(tmp) / "planar_web.json"
            save_simulation(res, db_path)
            export_web_json(res, json_path)

            web_meta = json.loads(json_path.read_text(encoding="utf-8"))["metadata"]
            self.assertEqual(len(web_meta["planarLords"]), 18)
            self.assertIn("soulContracts", web_meta)

            # Checkpoint save/restore preserves PlanarLords & SoulContracts losslessly
            store = SessionStore(Path(tmp) / "sessions.db")
            sid = "planar_ckpt_test"
            store.upsert_session(session_id=sid, seed=42, current_year=260, status="PAUSED")
            store.save_checkpoint(sid, eng, seq=260, reason="test")
            _, restored = store.restore_engine(sid)
            self.assertEqual(len(restored.world.planar_lords), 18)
            self.assertEqual(len(restored.world.soul_contracts), len(res.world.soul_contracts))

            # CLI `python -m simworld planar <db> --json`
            proc = subprocess.run(
                [sys.executable, "-m", "simworld", "planar", str(db_path), "--json"],
                capture_output=True,
                text=True,
                check=True,
                env={"PYTHONPATH": "src", **__import__("os").environ},
            )
            cli_data = json.loads(proc.stdout)
            self.assertEqual(len(cli_data["planarLords"]), 18)
            self.assertIn("soulContracts", cli_data)


if __name__ == "__main__":
    unittest.main()
