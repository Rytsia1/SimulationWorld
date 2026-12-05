"""Phase 9 (Steps 9.1-9.6) tests: Religion & Magic Generation + Canon & Magic Law Validation."""

from __future__ import annotations

import json
import random
import tempfile
import unittest
from pathlib import Path

from simworld.arcane_research import (
    ArcaneInstitutionType,
    MagicalDiscoveryCategory,
    get_settlement_arcane_institution_bonus,
    propose_and_validate_discovery,
    validate_world_magical_discoveries,
)
from simworld.canon import CanonValidator, load_default_canon
from simworld.cli import main as cli_main
from simworld.engine import SimulationConfig, SimulationEngine
from simworld.persistence import deserialize_engine_state, serialize_engine_state
from simworld.religion import (
    DoctrineStance,
    ReligiousInstitutionType,
    create_doctrine_variation,
    get_settlement_religion_modifiers,
    validate_world_religions,
)
from simworld.storage import (
    export_web_json,
    load_arcane_institutions,
    load_doctrine_variations,
    load_magical_discoveries,
    load_regional_practices,
    load_religious_institutions,
    save_simulation,
)


class Phase9ReligionMagicTests(unittest.TestCase):
    def test_step_9_1_religious_institutions_all_five_types_and_modifiers(self) -> None:
        engine = SimulationEngine(SimulationConfig(seed=42, years=10))
        engine.initialize()
        world = engine.world

        self.assertGreater(len(world.religious_institutions), 0)
        types_present = {i.institution_type for i in world.religious_institutions.values()}
        for expected in (
            ReligiousInstitutionType.TEMPLE,
            ReligiousInstitutionType.MONASTERY,
            ReligiousInstitutionType.RELIGIOUS_ORDER,
            ReligiousInstitutionType.PILGRIMAGE_SITE,
            ReligiousInstitutionType.RELIGIOUS_LEADERSHIP,
        ):
            self.assertIn(expected, types_present, f"Missing Year-0 religious institution type {expected}")

        # Verify leadership titles and bounded O(1) modifiers
        for inst in world.religious_institutions.values():
            self.assertTrue(inst.leader_title)
            self.assertIn(inst.deity_id, world.pantheon)

        host = world.living_settlements()[0]
        dev_delta, unrest_cut, pilgrim_pop = get_settlement_religion_modifiers(world, host)
        self.assertGreaterEqual(dev_delta, 0.0)
        self.assertLessEqual(dev_delta, 0.035)
        self.assertLessEqual(unrest_cut, 4.0)
        self.assertLessEqual(pilgrim_pop, 12)

    def test_step_9_2_regional_religious_practices_differ_across_regions_for_same_deity(self) -> None:
        engine = SimulationEngine(SimulationConfig(seed=42, years=10))
        engine.initialize()
        world = engine.world

        # Pick two settlements in different biomes/regions and assign the same deity to verify distinct traditions
        living = sorted(world.living_settlements(), key=lambda s: s.id)
        s1 = living[0]
        s2 = next(s for s in living[1:] if s.region_id != s1.region_id and s.biome != s1.biome)
        s2.dominant_faith_id = s1.dominant_faith_id

        from simworld.religion import _ensure_regional_practice

        p1 = _ensure_regional_practice(world, s1, str(s1.dominant_faith_id))
        p2 = _ensure_regional_practice(world, s2, str(s2.dominant_faith_id))
        self.assertIsNotNone(p1)
        self.assertIsNotNone(p2)
        self.assertEqual(p1.deity_id, p2.deity_id)
        self.assertNotEqual(p1.region_id, p2.region_id)
        self.assertNotEqual(p1.tradition_name, p2.tradition_name)
        self.assertNotEqual(p1.offering_custom, p2.offering_custom)
        self.assertNotEqual(p1.taboo, p2.taboo)

    def test_step_9_3_doctrine_variation_and_canon_guard(self) -> None:
        canon = load_default_canon()
        validator = CanonValidator(canon)

        # Valid variation on LIGHT keeps canonical domain & alignment
        ok = validator.validate_religious_doctrine(
            deity_id="LIGHT",
            doctrine_name="Contemplation of the Inner Sun",
            claimed_domain="Light",
            claimed_alignment="GOOD",
        )
        self.assertTrue(ok.valid)

        # Contradicting canonical domain must be rejected
        bad_domain = validator.validate_religious_doctrine(
            deity_id="LIGHT",
            doctrine_name="Solar Void Heresy",
            claimed_domain="Darkness",
            claimed_alignment="GOOD",
        )
        self.assertFalse(bad_domain.valid)
        self.assertTrue(any(v.code == "DOCTRINE_DOMAIN_CONTRADICTION" for v in bad_domain.violations))

        # Contradicting canonical alignment must be rejected
        bad_align = validator.validate_religious_doctrine(
            deity_id="LIGHT",
            doctrine_name="Tyranny of Ash",
            claimed_domain="Light",
            claimed_alignment="EVIL",
        )
        self.assertFalse(bad_align.valid)
        self.assertTrue(any(v.code == "DOCTRINE_ALIGNMENT_CONTRADICTION" for v in bad_align.violations))

        # Non-canonical deity must be rejected
        bad_deity = validator.validate_religious_doctrine(
            deity_id="CHAOS_NEW",
            doctrine_name="Cult of Chaos",
        )
        self.assertFalse(bad_deity.valid)
        self.assertTrue(any(v.code == "DOCTRINE_NON_CANON_DEITY" for v in bad_deity.violations))

        # Live world creation helper also enforces the canon gate
        engine = SimulationEngine(SimulationConfig(seed=42, years=10))
        engine.initialize()
        rejected = create_doctrine_variation(
            engine.world,
            deity_id="LIGHT",
            region_id=1,
            sect_name=None,
            name="Illegal Domain Twist",
            stance=DoctrineStance.REFORMIST,
            core_tenet="Light is actually Darkness.",
            interpretation_summary="Contradicts canon.",
            claimed_domain="Darkness",
        )
        self.assertIsNone(rejected)
        audit = validate_world_religions(engine.world)
        self.assertTrue(audit["valid"], audit["issues"])

    def test_step_9_4_arcane_institutions_all_five_types_and_bonus(self) -> None:
        engine = SimulationEngine(SimulationConfig(seed=42, years=10))
        engine.initialize()
        world = engine.world

        types_present = {i.institution_type for i in world.arcane_institutions.values()}
        for expected in (
            ArcaneInstitutionType.MAGE_ACADEMY,
            ArcaneInstitutionType.WIZARD_TOWER,
            ArcaneInstitutionType.MAGICAL_LIBRARY,
            ArcaneInstitutionType.ARCANE_RESEARCH_CENTER,
            ArcaneInstitutionType.MAGICAL_GUILD,
        ):
            self.assertIn(expected, types_present, f"Missing Year-0 arcane institution type {expected}")

        # Verify academy sync
        acad_sids = {
            i.settlement_id
            for i in world.arcane_institutions.values()
            if i.institution_type == ArcaneInstitutionType.MAGE_ACADEMY
        }
        for sid in acad_sids:
            self.assertTrue(world.settlements[sid].has_academy)
            arc_b, ward_b = get_settlement_arcane_institution_bonus(world, world.settlements[sid])
            self.assertGreater(arc_b, 0.0)
            self.assertLessEqual(arc_b, 0.24)
            self.assertLessEqual(ward_b, 0.45)

    def test_step_9_5_and_9_6_magical_research_and_magic_law_validation(self) -> None:
        canon = load_default_canon()
        validator = CanonValidator(canon)

        # Reject bypassing The Weave
        r1 = validator.validate_magical_discovery(
            name="Weaveless Singularity",
            category="NEW_SPELL",
            school="Evocation",
            bypasses_weave=True,
        )
        self.assertFalse(r1.valid)
        self.assertTrue(any(v.code == "MAGIC_LAW_WEAVE_BYPASS" for v in r1.violations))

        # Reject ignoring Dead Magic Zones
        r2 = validator.validate_magical_discovery(
            name="Null-Zone Piercer",
            category="NEW_ENCHANTMENT",
            school="Abjuration",
            ignores_dead_magic=True,
        )
        self.assertFalse(r2.valid)
        self.assertTrue(any(v.code == "MAGIC_LAW_DMZ_BYPASS" for v in r2.violations))

        # Reject altering canonical 4 continental Ley Lines
        r3 = validator.validate_magical_discovery(
            name="Fifth Meridian Forge",
            category="MAGICAL_APPLICATION",
            school="Transmutation",
            alters_ley_line_count=True,
            ley_line_count_after=5,
        )
        self.assertFalse(r3.valid)
        self.assertTrue(any(v.code == "MAGIC_LAW_LEY_COUNT_VIOLATION" for v in r3.violations))

        # Reject zero-cost Forbidden Experiment
        r4 = validator.validate_magical_discovery(
            name="Costless Karsite Siphon",
            category="FORBIDDEN_EXPERIMENT",
            school="Necromancy",
            weave_cost=0.0,
        )
        self.assertFalse(r4.valid)
        self.assertTrue(any(v.code == "MAGIC_LAW_FREE_FORBIDDEN_COST" for v in r4.violations))

        # Valid Forbidden Experiment with real Weave cost is allowed
        r5 = validator.validate_magical_discovery(
            name="Overclocked Ley-Siphon",
            category="FORBIDDEN_EXPERIMENT",
            school="Evocation",
            weave_cost=4.5,
        )
        self.assertTrue(r5.valid)

        # Run a 300-year simulation and verify periodic discoveries & full canon compliance
        engine = SimulationEngine(SimulationConfig(seed=42, years=300))
        res = engine.run()
        world = res.world
        self.assertGreater(len(world.magical_discoveries), 1)
        self.assertTrue(res.stats["religion_canon_valid"])
        self.assertTrue(res.stats["magic_law_valid"])

        audit = validate_world_magical_discoveries(world)
        self.assertTrue(audit["valid"], audit["issues"])

        # Direct rejection through propose_and_validate_discovery for a law-breaking proposal
        inst = next(iter(world.arcane_institutions.values()))
        host = world.settlements[inst.settlement_id]
        blocked = propose_and_validate_discovery(
            world,
            inst,
            host,
            None,
            MagicalDiscoveryCategory.NEW_SPELL,
            random.Random(1),
            candidate_override={"name": "Illegal Weave Bypass", "bypasses_weave": True},
        )
        self.assertIsNone(blocked)

    def test_full_parity_checkpoint_sqlite_web_json_and_cli(self) -> None:
        engine = SimulationEngine(SimulationConfig(seed=42, years=120))
        res = engine.run()

        # 1. Lossless checkpoint round-trip
        blob = serialize_engine_state(engine.export_state())
        restored = SimulationEngine.from_state(deserialize_engine_state(blob))
        self.assertEqual(len(restored.world.religious_institutions), len(res.world.religious_institutions))
        self.assertEqual(len(restored.world.regional_practices), len(res.world.regional_practices))
        self.assertEqual(len(restored.world.doctrine_variations), len(res.world.doctrine_variations))
        self.assertEqual(len(restored.world.arcane_institutions), len(res.world.arcane_institutions))
        self.assertEqual(len(restored.world.magical_discoveries), len(res.world.magical_discoveries))

        # 2. SQLite + Web JSON + CLI
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "phase9.db"
            web_path = Path(td) / "phase9_web.json"
            save_simulation(res, db_path, export_jsonl=False)
            export_web_json(res, web_path)

            r_insts = load_religious_institutions(db_path)
            r_pracs = load_regional_practices(db_path)
            r_docs = load_doctrine_variations(db_path)
            a_insts = load_arcane_institutions(db_path)
            m_discs = load_magical_discoveries(db_path)

            self.assertEqual(len(r_insts), len(res.world.religious_institutions))
            self.assertEqual(len(r_pracs), len(res.world.regional_practices))
            self.assertEqual(len(r_docs), len(res.world.doctrine_variations))
            self.assertEqual(len(a_insts), len(res.world.arcane_institutions))
            self.assertEqual(len(m_discs), len(res.world.magical_discoveries))

            web = json.loads(web_path.read_text(encoding="utf-8"))
            self.assertIn("religion", web["metadata"])
            self.assertIn("arcane", web["metadata"])
            self.assertTrue(web["metadata"]["religion"]["canonValid"])
            self.assertTrue(web["metadata"]["arcane"]["magicLawValid"])

            # CLI exit codes
            self.assertEqual(cli_main(["religion", str(db_path)]), 0)
            self.assertEqual(cli_main(["arcane", str(db_path)]), 0)


if __name__ == "__main__":
    unittest.main()
