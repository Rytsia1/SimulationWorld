"""Comprehensive tests for Phase 0 audit fixes and Phase 1 Canon Registry, Validator & Historical Anchors."""

from __future__ import annotations

import json
import random
import tempfile
import unittest
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from simworld.canon import (
    AnchorMode,
    CanonConstraints,
    CanonEntity,
    CanonEntityType,
    CanonRegistry,
    CanonValidator,
    CanonViolationError,
    EnforcementMode,
    HistoricalAnchor,
    load_canon_with_overlay,
    load_default_canon,
)
from simworld.cli import main as cli_main
from simworld.config import SimulationConfig
from simworld.engine import SimulationEngine
from simworld.models import DeityState
from simworld.pantheon import (
    PANTHEON_RAW,
    _check_mortal_ascension,
    register_deity,
)
from simworld.persistence import deserialize_engine_state, serialize_engine_state
from simworld.races import RACE_CATALOG
from simworld.storage import (
    export_web_json,
    load_canon_constraints,
    load_canon_entities,
    load_historical_anchors,
    save_simulation,
)


class TestPhase0PantheonRaceAuditFix(unittest.TestCase):
    """Verify the Phase 0 audit fix aligning pantheon.json preferred_races with races.json."""

    def test_all_pantheon_preferred_races_resolve_against_race_catalog(self) -> None:
        valid_group_aliases = {"dragonborn_metallic", "dragonborn_chromatic"}
        for deity in PANTHEON_RAW:
            for pref in deity.get("preferred_races", []):
                self.assertTrue(
                    pref in RACE_CATALOG or pref in valid_group_aliases,
                    f"Deity {deity['id']} references unknown preferred_race '{pref}'",
                )


class TestCanonRegistryAndValidator(unittest.TestCase):
    """Verify Steps 1.1 - 1.5: Entities, Constraints, Registry, Validator & Historical Anchors."""

    def test_default_canon_bootstraps_all_entity_types_and_anchors(self) -> None:
        reg = load_default_canon()
        self.assertEqual(len(reg.list_entities(CanonEntityType.DEITY)), 10)
        self.assertEqual(len(reg.list_entities(CanonEntityType.RACE)), len(RACE_CATALOG))
        self.assertGreaterEqual(len(reg.list_entities(CanonEntityType.CONTINENT)), 1)
        self.assertGreaterEqual(len(reg.list_entities(CanonEntityType.MAGICAL_LAW)), 2)
        self.assertEqual(len(reg.list_entities(CanonEntityType.ANCIENT_CIVILIZATION)), 4)
        self.assertGreaterEqual(len(reg.list_entities(CanonEntityType.UNIQUE_ARTIFACT)), 5)
        self.assertGreaterEqual(len(reg.list_anchors()), 5)

        # Immutability queries
        self.assertTrue(reg.is_immutable("deity:LIGHT"))
        self.assertTrue(reg.is_immutable("deity:LIGHT", "domain"))
        self.assertFalse(reg.is_immutable("deity:LIGHT", "worshiper_count"))
        self.assertTrue(reg.is_immutable("anchor:riftfall_arrival"))

        # Constraint queries
        self.assertFalse(reg.check_constraint("allow_new_deities"))
        self.assertTrue(reg.check_constraint("allow_forgotten_domain_ascension"))
        self.assertFalse(reg.check_constraint("allow_new_races"))
        self.assertFalse(reg.check_constraint("allow_alter_historical_anchors"))

    def test_registry_blocks_overwriting_immutable_entity_without_override(self) -> None:
        reg = load_default_canon()
        rogue = CanonEntity(
            id="deity:LIGHT",
            entity_type=CanonEntityType.DEITY,
            name="False Dawn",
            immutable=True,
        )
        with self.assertRaises(CanonViolationError):
            reg.register_entity(rogue)

    def test_validator_rejects_new_deity_when_allow_new_deities_false(self) -> None:
        reg = load_default_canon()
        validator = CanonValidator(reg)

        res = validator.validate_new_deity("CHAOS", "Xarath", "CHAOS", "EVIL")
        self.assertFalse(res.valid)
        self.assertEqual(res.violations[0].code, "NEW_DEITY_FORBIDDEN")
        self.assertGreaterEqual(reg.violations_blocked, 1)

        # STRICT mode must raise CanonViolationError
        strict_reg = load_default_canon(strict=True)
        strict_validator = CanonValidator(strict_reg)
        with self.assertRaises(CanonViolationError):
            strict_validator.validate_new_deity("CHAOS", "Xarath", "CHAOS", "EVIL")

        # Integration with pantheon.register_deity
        engine = SimulationEngine(SimulationConfig(seed=42, years=1))
        new_god = DeityState(
            id="CHAOS",
            name="Xarath",
            epithet="Lord of Entropy",
            domain="CHAOS",
            alignment="EVIL",
            preferred_races=("tiefling",),
            orthodox_sect="Cult of Entropy",
            passive_modifiers={},
        )
        self.assertFalse(register_deity(engine.world, new_god))
        self.assertNotIn("CHAOS", engine.world.pantheon)

        # If allow_new_deities is explicitly enabled, validator permits it
        engine.canon.constraints.allow_new_deities = True
        self.assertTrue(register_deity(engine.world, new_god))
        self.assertIn("CHAOS", engine.world.pantheon)

    def test_soft_guard_mortal_ascension_on_forgotten_vs_active_deity(self) -> None:
        reg = load_default_canon()
        validator = CanonValidator(reg)

        # Active canonical deity cannot be renamed/replaced
        active_res = validator.validate_deity_mutation(
            "LIGHT",
            {"name": "Usurper", "epithet": "False Light"},
            current_rank="GREATER",
            is_mortal_ascension=True,
            current_deity_count=10,
        )
        self.assertFalse(active_res.valid)

        # FORGOTTEN domain throne CAN be claimed via Soft-Guard without increasing deity count
        forgotten_res = validator.validate_deity_mutation(
            "LIGHT",
            {"name": "Hero Aelar", "epithet": "The Ascended", "domain": "LIGHT", "alignment": "GOOD"},
            current_rank="FORGOTTEN",
            is_mortal_ascension=True,
            current_deity_count=10,
        )
        self.assertTrue(forgotten_res.valid)

        # Even during FORGOTTEN ascension, altering canonical domain or alignment is rejected
        domain_corrupt_res = validator.validate_deity_mutation(
            "LIGHT",
            {"name": "Hero Aelar", "domain": "CHAOS", "alignment": "EVIL"},
            current_rank="FORGOTTEN",
            is_mortal_ascension=True,
            current_deity_count=10,
        )
        self.assertFalse(domain_corrupt_res.valid)

        # When allow_forgotten_domain_ascension=False, mortal ascension is blocked in pantheon.py
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        eng.canon.constraints.allow_forgotten_domain_ascension = False
        light = eng.world.pantheon["LIGHT"]
        orig_name = light.name
        light.divine_rank = "FORGOTTEN"
        # Make settlement 1's ruler an eligible Lv 15 Chosen hero
        s1 = eng.world.settlements[1]
        ruler = eng.world.characters[s1.ruler_id]
        ruler.is_chosen = True
        ruler.level = 15
        # Use an RNG whose first random() <= 0.035 so ascension attempt fires
        fixed_rng = random.Random(42)
        with patch.object(fixed_rng, "random", return_value=0.01):
            _check_mortal_ascension(eng.world, fixed_rng, eng._emit)
        self.assertEqual(eng.world.pantheon["LIGHT"].name, orig_name)
        self.assertGreaterEqual(eng.canon.violations_blocked, 1)

    def test_race_and_unique_artifact_validation(self) -> None:
        reg = load_default_canon()
        validator = CanonValidator(reg)

        # Unregistered race rejected
        self.assertFalse(validator.validate_race("dragon_godkin", "Dragon Godkin").valid)
        # Canonical race accepted
        self.assertTrue(validator.validate_race("high_elf", "Elf").valid)
        # Emergent canonical race respects allow_emergent_canonical_races
        self.assertTrue(validator.validate_race("half_elf", "Half-Elf", is_emergent=True).valid)
        reg.constraints.allow_emergent_canonical_races = False
        self.assertFalse(validator.validate_race("half_elf", "Half-Elf", is_emergent=True).valid)

        # Unique artifact duplicate rejected
        dup = validator.validate_artifact("Dawnbreaker", "Blade", existing_names={"Dawnbreaker"}, current_count=1)
        self.assertFalse(dup.valid)
        self.assertEqual(dup.violations[0].code, "DUPLICATE_UNIQUE_ARTIFACT")

        # Canonical unique artifact archetype mismatch rejected
        wrong_arch = validator.validate_artifact("Dawnbreaker", "Crown", existing_names=set(), current_count=1)
        self.assertFalse(wrong_arch.valid)
        self.assertEqual(wrong_arch.violations[0].code, "CANON_ARTIFACT_ARCHETYPE_MISMATCH")

    def test_historical_anchor_protection_and_timeline_emission(self) -> None:
        reg = load_default_canon()
        validator = CanonValidator(reg)

        # Attempting to move Year 1 Riftfall Arrival to Year 50 is rejected
        moved = validator.validate_historical_event(
            year=50,
            event_type="HUMAN_ARRIVAL",
            target_anchor_id="anchor:riftfall_arrival",
        )
        self.assertFalse(moved.valid)
        self.assertEqual(moved.violations[0].code, "HISTORICAL_ANCHOR_RESCHEDULED")

        # Contradicting an immutable fact on Riftfall Arrival is rejected
        contradiction = validator.validate_historical_event(
            year=1,
            event_type="HUMAN_ARRIVAL",
            target_anchor_id="anchor:riftfall_arrival",
            fact_overrides={"landing_settlement": "Wrongport"},
        )
        self.assertFalse(contradiction.valid)
        self.assertEqual(contradiction.violations[0].code, "HISTORICAL_ANCHOR_FACT_CONTRADICTION")

        # Procedural events in the same era that don't contradict facts are allowed
        ok_proc = validator.validate_historical_event(
            year=1,
            event_type="KINGDOM_FOUNDED",
            summary="A new procedural kingdom formed.",
        )
        self.assertTrue(ok_proc.valid)

        # Custom JSON overlay with TIMELINE_EVENT anchor at Year 25 + pinned ancient civ name
        custom_payload = {
            "entities": [
                {
                    "id": "ancient_civ:aether_spires",
                    "entity_type": "ANCIENT_CIVILIZATION",
                    "name": "The Aetherial Spires",
                    "immutable": True,
                    "attributes": {
                        "archetype": "ARCANE_SPIRES",
                        "pinned_name": "The Eternal Conclave of Sol-Vaelor",
                        "pinned_fall_year": -2500,
                        "fall_cause": "a pre-timeline Weave Collapse (the First Hubris)",
                    },
                }
            ],
            "historical_anchors": [
                {
                    "id": "anchor:eclipse_concord",
                    "name": "The Eclipse Concord",
                    "year": 25,
                    "era": "Age of Arrival",
                    "anchor_mode": "TIMELINE_EVENT",
                    "event_type": "CANON_ECLIPSE_CONCORD",
                    "impact_score": 10,
                    "summary": "CANON ANCHOR: Under a triple eclipse, the skies darkened across the continent.",
                    "immutable_facts": {"eclipse_year": 25},
                    "locked_entity_ids": ["continent:shattered_continent"],
                    "allow_procedural_context": True,
                }
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            canon_file = Path(tmp) / "custom_canon.json"
            canon_file.write_text(json.dumps(custom_payload), encoding="utf-8")

            eng = SimulationEngine(
                SimulationConfig(seed=42, years=30, snapshot_interval=10, canon_path=str(canon_file))
            )
            res = eng.run()

            # Pinned ancient civ name respected
            self.assertEqual(
                res.world.ancient_civilizations["aether_spires"].name,
                "The Eternal Conclave of Sol-Vaelor",
            )
            self.assertEqual(res.world.ancient_civilizations["aether_spires"].fall_year, -2500)

            # Year 1 HUMAN_ARRIVAL occurred exactly once and linked to anchor:riftfall_arrival
            arrivals = [e for e in res.events if e.event_type == "HUMAN_ARRIVAL"]
            self.assertEqual(len(arrivals), 1)
            rift_anchor = eng.canon.get_anchor("anchor:riftfall_arrival")
            self.assertIsNotNone(rift_anchor)
            self.assertTrue(rift_anchor.triggered)
            self.assertEqual(rift_anchor.triggered_event_id, arrivals[0].id)

            # Custom Year 25 TIMELINE_EVENT anchor emitted cleanly while world kept simulating
            eclipse_events = [e for e in res.events if e.event_type == "CANON_ECLIPSE_CONCORD"]
            self.assertEqual(len(eclipse_events), 1)
            self.assertEqual(eclipse_events[0].year, 25)
            eclipse_anchor = eng.canon.get_anchor("anchor:eclipse_concord")
            self.assertIsNotNone(eclipse_anchor)
            self.assertTrue(eclipse_anchor.triggered)
            self.assertEqual(eclipse_anchor.triggered_event_id, eclipse_events[0].id)
            self.assertGreater(len(res.world.living_settlements()), 0)

            # Full world-state validation passes cleanly
            self.assertTrue(eng.canon_validator.validate_world_state(res.world).valid)

    def test_checkpoint_sqlite_web_json_and_cli_roundtrip(self) -> None:
        cfg = SimulationConfig(seed=17, years=40, snapshot_interval=10)
        eng1 = SimulationEngine(cfg)
        eng1.initialize()
        for _ in range(20):
            eng1.step_year()

        blob = serialize_engine_state(eng1.export_state())
        restored = SimulationEngine.from_state(deserialize_engine_state(blob))
        self.assertEqual(len(restored.canon.entities), len(eng1.canon.entities))
        self.assertEqual(len(restored.canon.anchors), len(eng1.canon.anchors))
        self.assertTrue(restored.canon.get_anchor("anchor:riftfall_arrival").triggered)

        for _ in range(20):
            eng1.step_year()
            restored.step_year()

        r1 = eng1.finalize()
        r2 = restored.finalize()
        self.assertEqual(r1.stats["final_population"], r2.stats["final_population"])
        self.assertEqual(len(r1.events), len(r2.events))

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "canon_test.db"
            web_path = Path(tmp) / "canon_web.json"
            save_simulation(r1, db_path, export_jsonl=False)
            export_web_json(r1, web_path)

            ents = load_canon_entities(db_path)
            ancs = load_historical_anchors(db_path)
            cons = load_canon_constraints(db_path)
            self.assertEqual(len(ents), len(eng1.canon.entities))
            self.assertEqual(len(ancs), len(eng1.canon.anchors))
            self.assertFalse(cons["allow_new_deities"])
            self.assertTrue(cons["allow_forgotten_domain_ascension"])

            web_data = json.loads(web_path.read_text(encoding="utf-8"))
            self.assertIn("canon", web_data["metadata"])
            self.assertEqual(web_data["metadata"]["canon"]["entitiesCount"], len(ents))

            buf = StringIO()
            with patch("sys.stdout", buf):
                rc = cli_main(["canon", str(db_path), "--type", "DEITY"])
            self.assertEqual(rc, 0)
            output = buf.getvalue()
            self.assertIn("CANON REGISTRY", output)
            self.assertIn("Solarius", output)
            self.assertIn("Historical Anchors:", output)


if __name__ == "__main__":
    unittest.main()
