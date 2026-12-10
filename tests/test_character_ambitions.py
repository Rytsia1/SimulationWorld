"""Comprehensive tests for 36 Personality Traits, 12 Complexes & Deep Flaws, and 14 Multi-Stage Ambition Arcs."""

from __future__ import annotations

import random
import tempfile
import unittest
from pathlib import Path

from simworld.ai import choose_ruler_action
from simworld.ambitions import (
    AMBITION_CATALOG,
    FLAW_CATALOG,
    PERSONALITY_TRAIT_CATALOG,
    _resolve_ambition_climax,
    can_add_flaw,
    can_add_personality_trait,
    get_character_action_biases,
    get_character_fertility_multiplier,
    get_commander_psychology_modifier,
    initialize_character_psychology,
    react_character_to_event,
    serialize_character_psychology,
)
from simworld.characters import format_character_biography, generate_character_biography_from_db
from simworld.config import SimulationConfig
from simworld.engine import SimulationEngine
from simworld.models import Character
from simworld.notables import build_notables
from simworld.persistence import SessionStore
from simworld.storage import save_simulation
from simworld.updates import serialize_settlement_snapshot
from simworld.warfare import declare_war


class TestCharacterAmbitionsAndPsychology(unittest.TestCase):
    def test_catalog_completeness_and_zero_overlap(self) -> None:
        self.assertEqual(len(PERSONALITY_TRAIT_CATALOG), 36)
        self.assertEqual(len(FLAW_CATALOG), 12)
        self.assertEqual(len(AMBITION_CATALOG), 14)

        expected_36 = {
            "Brave", "Calm", "Chaste", "Content", "Diligent", "Forgiving",
            "Generous", "Gregarious", "Honest", "Humble", "Just", "Patient",
            "Temperate", "Trusting", "Zealous", "Compassionate", "Fickle",
            "Craven", "Wrathful", "Lustful", "Ambitious", "Lazy", "Vengeful",
            "Greedy", "Shy", "Deceitful", "Arrogant", "Arbitrary", "Impatient",
            "Gluttonous", "Paranoid", "Cynical", "Callous", "Sadistic",
            "Stubborn", "Eccentric",
        }
        actual_36 = {spec.label for spec in PERSONALITY_TRAIT_CATALOG.values()}
        self.assertEqual(actual_36, expected_36)

        # Ensure zero label overlap between 36 Personality Traits and 12 Complexes/Deep Flaws
        flaw_labels = {spec.label for spec in FLAW_CATALOG.values()}
        self.assertEqual(actual_36 & flaw_labels, set())

        # Ensure all 7 complexes and key requested ambitions exist
        for cid in (
            "GOD_COMPLEX", "SUPERIORITY_COMPLEX", "INFERIORITY_COMPLEX",
            "MESSIAH_COMPLEX", "MARTYR_COMPLEX", "PERSECUTION_COMPLEX", "HERO_COMPLEX",
        ):
            self.assertIn(cid, FLAW_CATALOG)
            self.assertEqual(FLAW_CATALOG[cid].category, "COMPLEX")
        for aid in (
            "MORTAL_ASCENSION", "SEEK_IMMORTALITY", "RELIC_COLLECTOR",
            "DRAGON_SLAYER", "DRAGON_FRIEND", "GRAND_CONQUEROR", "USURP_POWER",
        ):
            self.assertIn(aid, AMBITION_CATALOG)

    def test_conflict_enforcement_across_traits_and_complexes(self) -> None:
        ch = Character(
            id=1, name="Aldric", house="Vane", age=28, parent_id=None, alive=True,
            traits={"courage": 0.8, "cunning": 0.6, "ambition": 0.9, "caution": 0.3, "empathy": 0.2, "curiosity": 0.7},
            birth_year=1,
        )
        ch.personality_traits = ["brave", "humble"]
        self.assertFalse(can_add_personality_trait(ch, "craven"))
        self.assertFalse(can_add_personality_trait(ch, "arrogant"))
        self.assertTrue(can_add_personality_trait(ch, "eccentric"))

        # Humble blocks GOD_COMPLEX and SUPERIORITY_COMPLEX
        self.assertFalse(can_add_flaw(ch, "GOD_COMPLEX"))
        self.assertFalse(can_add_flaw(ch, "SUPERIORITY_COMPLEX"))
        self.assertTrue(can_add_flaw(ch, "MARTYR_COMPLEX"))

        ch.personality_traits = ["arrogant", "ambitious", "zealous"]
        self.assertTrue(can_add_flaw(ch, "GOD_COMPLEX"))
        ch.flaws.append("GOD_COMPLEX")
        self.assertFalse(can_add_flaw(ch, "INFERIORITY_COMPLEX"))
        self.assertFalse(can_add_flaw(ch, "MARTYR_COMPLEX"))

    def test_determinism_and_non_ruler_agency(self) -> None:
        r1 = SimulationEngine(SimulationConfig(seed=77, years=180)).run()
        r2 = SimulationEngine(SimulationConfig(seed=77, years=180)).run()

        sig1 = [
            (c.id, tuple(c.personality_traits), tuple(c.flaws), c.ambition_id, c.ambition_stage, c.ambition_progress, c.epithet)
            for c in sorted(r1.world.characters.values(), key=lambda x: x.id)
        ]
        sig2 = [
            (c.id, tuple(c.personality_traits), tuple(c.flaws), c.ambition_id, c.ambition_stage, c.ambition_progress, c.epithet)
            for c in sorted(r2.world.characters.values(), key=lambda x: x.id)
        ]
        self.assertEqual(sig1, sig2)

        # Verify characters have valid non-conflicting traits & complexes
        chars = list(r1.world.characters.values())
        self.assertTrue(any(len(c.personality_traits) == 3 for c in chars))
        self.assertTrue(any(len(c.flaws) >= 1 for c in chars))
        self.assertTrue(any(c.ambition_id is not None for c in chars))

        # Verify non-rulers (HEIR / CONSORT / ADVENTURER) also pursue ambitions
        non_rulers_with_ambition = [
            c for c in chars
            if c.role not in ("RULER", "FOUNDER") and (c.ambition_id is not None or c.completed_ambitions)
        ]
        self.assertGreater(len(non_rulers_with_ambition), 0)

        # Verify no character holds conflicting traits or flaws
        for c in chars:
            self.assertLessEqual(len(c.personality_traits), 3)
            self.assertLessEqual(len(c.flaws), 2)
            for tid in c.personality_traits:
                spec = PERSONALITY_TRAIT_CATALOG[tid]
                self.assertEqual(set(c.personality_traits) & set(spec.conflicts_with), set())
            for fid in c.flaws:
                fspec = FLAW_CATALOG[fid]
                self.assertEqual(set(c.flaws) & set(fspec.conflicts_with), set())
                self.assertEqual(set(c.personality_traits) & set(fspec.trait_conflicts), set())

    def test_world_integrated_climaxes(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=10))
        eng.initialize()
        world = eng.world
        home = world.living_settlements()[0]
        ruler = world.characters[home.ruler_id]
        rng = random.Random(1234)

        # 1. MORTAL_ASCENSION claims a FORGOTTEN domain in world.pantheon
        first_deity = next(iter(world.pantheon.values()))
        first_deity.divine_rank = "FORGOTTEN"
        ruler.ambition_id = "MORTAL_ASCENSION"
        ruler.ambition_stage = 3
        ruler.ambition_progress = 100.0
        ruler.ambition_status = "ACTIVE"
        ruler.flaws = ["GOD_COMPLEX"]
        ruler.personality_traits = ["arrogant", "ambitious", "patient"]
        _resolve_ambition_climax(world, ruler, home, random.Random(99), eng._emit, eng._kill_character, declare_war)
        self.assertIn("MORTAL_ASCENSION", ruler.completed_ambitions)
        self.assertIsNotNone(ruler.epithet)
        self.assertTrue(first_deity.name == ruler.name or ruler.is_chosen)

        # 2. DRAGON_SLAYER lowers world.dragon_population
        world.dragon_population = 50
        slayer = Character(
            id=9901, name="Bram", house="Iron", age=30, parent_id=None, alive=True,
            traits={"courage": 0.9, "cunning": 0.6, "ambition": 0.8, "caution": 0.4, "empathy": 0.4, "curiosity": 0.5},
            birth_year=1, settlement_id=home.id, role="ADVENTURER", level=14,
            personality_traits=["brave", "stubborn", "patient"],
            ambition_id="DRAGON_SLAYER", ambition_stage=3, ambition_progress=100.0, ambition_status="ACTIVE",
        )
        world.characters[slayer.id] = slayer
        _resolve_ambition_climax(world, slayer, home, random.Random(7), eng._emit, eng._kill_character, declare_war)
        if slayer.alive:
            self.assertLess(world.dragon_population, 50)
            self.assertGreaterEqual(slayer.dragons_slain, 1)

        # 3. RELIC_COLLECTOR creates/recovers an artifact & increments relics_collected
        collector = Character(
            id=9902, name="Lyra", house="Gold", age=32, parent_id=None, alive=True,
            traits={"courage": 0.6, "cunning": 0.85, "ambition": 0.8, "caution": 0.5, "empathy": 0.4, "curiosity": 0.9},
            birth_year=1, settlement_id=home.id, role="HEIR", level=8,
            personality_traits=["greedy", "diligent", "eccentric"],
            ambition_id="RELIC_COLLECTOR", ambition_stage=3, ambition_progress=100.0, ambition_status="ACTIVE",
        )
        world.characters[collector.id] = collector
        _resolve_ambition_climax(world, collector, home, rng, eng._emit, eng._kill_character, declare_war)
        self.assertIn("RELIC_COLLECTOR", collector.completed_ambitions)
        self.assertGreaterEqual(collector.relics_collected, 1)

        # 4. USURP_POWER lets a non-ruler seize the throne
        usurper = Character(
            id=9903, name="Caspian", house="Shade", age=29, parent_id=None, alive=True,
            traits={"courage": 0.6, "cunning": 0.95, "ambition": 0.95, "caution": 0.4, "empathy": 0.1, "curiosity": 0.5},
            birth_year=1, settlement_id=home.id, role="HEIR", level=9,
            skills={"intrigue": 95},
            personality_traits=["deceitful", "ambitious", "callous"],
            flaws=["INFERIORITY_COMPLEX"],
            ambition_id="USURP_POWER", ambition_stage=3, ambition_progress=100.0, ambition_status="ACTIVE",
        )
        world.characters[usurper.id] = usurper
        # Try with a seed where coup succeeds
        for s_seed in range(1, 20):
            usurper.alive = True
            usurper.ambition_status = "ACTIVE"
            usurper.role = "HEIR"
            home.ruler_id = ruler.id
            ruler.alive = True
            ruler.skills["intrigue"] = 10
            ruler.flaws = ["DECADENT"]
            _resolve_ambition_climax(world, usurper, home, random.Random(s_seed), eng._emit, eng._kill_character, declare_war)
            if home.ruler_id == usurper.id:
                break
        self.assertEqual(home.ruler_id, usurper.id)
        self.assertEqual(usurper.role, "RULER")

    def test_modifiers_and_life_event_evolution(self) -> None:
        ch = Character(
            id=50, name="Sera", house="Dusk", age=26, parent_id=None, alive=True,
            traits={"courage": 0.7, "cunning": 0.6, "ambition": 0.8, "caution": 0.4, "empathy": 0.3, "curiosity": 0.5},
            birth_year=1,
            personality_traits=["brave", "wrathful", "lustful"],
            flaws=["BLOODLUST"],
            ambition_id="GRAND_CONQUEROR",
            ambition_stage=2,
            ambition_status="ACTIVE",
        )
        self.assertGreater(get_commander_psychology_modifier(ch), 0.10)
        self.assertGreater(get_character_fertility_multiplier(ch), 1.2)
        biases = get_character_action_biases(ch)
        self.assertGreater(biases.get("RAID_CONQUER", 0.0), 0.25)

        ch2 = Character(
            id=51, name="Milo", house="Calm", age=26, parent_id=None, alive=True,
            traits={"courage": 0.2, "cunning": 0.5, "ambition": 0.3, "caution": 0.8, "empathy": 0.8, "curiosity": 0.5},
            birth_year=1,
            personality_traits=["craven", "chaste", "calm"],
            flaws=["DECADENT"],
        )
        self.assertLess(get_commander_psychology_modifier(ch2), -0.10)
        self.assertLess(get_character_fertility_multiplier(ch2), 0.75)

        # Life-event evolution on CITY_SACKED trauma
        eng = SimulationEngine(SimulationConfig(seed=11, years=5))
        eng.initialize()
        home = eng.world.living_settlements()[0]
        victim = eng.world.characters[home.ruler_id]
        victim.flaws.clear()
        victim.personality_traits = ["ambitious", "stubborn", "vengeful"]
        victim.flaw_cooldown_until = 0
        evolved = False
        for s_seed in range(1, 30):
            victim.flaw_cooldown_until = 0
            react_character_to_event(eng.world, "CITY_SACKED", [victim.id], home.id, random.Random(s_seed), eng._emit)
            if victim.flaws:
                evolved = True
                break
        self.assertTrue(evolved)

    def test_persistence_sqlite_notables_and_snapshot_round_trip(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=120))
        res = eng.run()

        # Notables payload carries full psychology schema
        notables = build_notables(res.world, res.events, limit=15)
        self.assertGreater(len(notables), 0)
        sample = notables[0]
        self.assertIn("personalityTraits", sample)
        self.assertIn("flaws", sample)
        self.assertIn("ambition", sample)
        self.assertIn("epithet", sample)

        # SettlementSnapshot serialization carries ruler psychology fields
        ss_dict = serialize_settlement_snapshot(res.settlement_snapshots[-1])
        self.assertIn("rulerEpithet", ss_dict)
        self.assertIn("rulerPersonalityTraits", ss_dict)
        self.assertIn("rulerAmbition", ss_dict)
        self.assertIn("rulerFlaws", ss_dict)

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "ambitions_test.db"
            save_simulation(res, db_path)
            bio = generate_character_biography_from_db(db_path, sample["id"])
            self.assertTrue(bio["found"])
            self.assertIn("personality_traits", bio)
            self.assertIn("flaws", bio)
            self.assertIn("ambition_label", bio)
            txt = format_character_biography(bio)
            self.assertIn("Traits  :", txt)
            self.assertIn("Complex :", txt)
            self.assertIn("Ambition:", txt)

            # Checkpoint save/restore preserves all new Character fields losslessly
            store = SessionStore(Path(tmp) / "sessions.db")
            sid = "test_psych_ckpt"
            store.upsert_session(session_id=sid, seed=42, current_year=120, status="PAUSED")
            store.save_checkpoint(sid, eng, seq=120, reason="test")
            _, restored = store.restore_engine(sid)
            orig_c = res.world.characters[sample["id"]]
            rest_c = restored.world.characters[sample["id"]]
            self.assertEqual(orig_c.personality_traits, rest_c.personality_traits)
            self.assertEqual(orig_c.flaws, rest_c.flaws)
            self.assertEqual(orig_c.ambition_id, rest_c.ambition_id)
            self.assertEqual(orig_c.ambition_progress, rest_c.ambition_progress)
            self.assertEqual(orig_c.epithet, rest_c.epithet)
            self.assertEqual(orig_c.completed_ambitions, rest_c.completed_ambitions)


if __name__ == "__main__":
    unittest.main()
