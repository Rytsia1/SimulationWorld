"""Comprehensive tests for Phase 2 Procedural Generation Framework (Steps 2.1 - 2.6)."""

from __future__ import annotations

import json
import random
import tempfile
import unittest
from io import StringIO
from pathlib import Path
from typing import Any
from unittest.mock import patch

from simworld.canon import CanonValidator, load_default_canon
from simworld.cli import main as cli_main
from simworld.config import SimulationConfig
from simworld.engine import SimulationEngine
from simworld.generation import (
    BaseGenerator,
    DeterministicSeedManager,
    GenerationContext,
    GenerationResult,
    GenerationTemplate,
    GeneratorRegistry,
    NumericRangeRule,
    ProvenanceStore,
    TemplateRegistry,
    WeightModifier,
    WeightedOption,
    WeightedSlot,
    build_default_generator_registry,
    build_default_template_registry,
)
from simworld.persistence import deserialize_engine_state, serialize_engine_state
from simworld.storage import (
    export_web_json,
    load_provenance,
    load_worldgen_meta,
    save_simulation,
)


class _DummyRootGen(BaseGenerator):
    name = "dummy_root"
    domain = "test"
    version = "1.0.0"
    dependencies = ()

    def generate(self, context: GenerationContext, rng: random.Random, *, derived_seed: int, **params: Any) -> GenerationResult:
        val = rng.randint(1, 10_000)
        rec = self.record_provenance(
            context,
            entity_type="dummy_root",
            entity_id="r1",
            derived_seed=derived_seed,
            metadata={"val": val},
        )
        return GenerationResult(
            generator_name=self.name,
            domain=self.domain,
            generator_version=self.version,
            derived_seed=derived_seed,
            outputs=val,
            provenance_records=[rec],
        )


class _DummyChildGen(BaseGenerator):
    name = "dummy_child"
    domain = "test"
    version = "1.2.0"
    dependencies = ("dummy_root",)

    def generate(self, context: GenerationContext, rng: random.Random, *, derived_seed: int, **params: Any) -> GenerationResult:
        parent_val = context.shared_artifacts["dummy_root"]
        val = parent_val + rng.randint(1, 100)
        rec = self.record_provenance(
            context,
            entity_type="dummy_child",
            entity_id="c1",
            derived_seed=derived_seed,
            parent_entities=("dummy_root:r1",),
            metadata={"val": val},
        )
        return GenerationResult(
            generator_name=self.name,
            domain=self.domain,
            generator_version=self.version,
            derived_seed=derived_seed,
            outputs=val,
            provenance_records=[rec],
        )


class _CyclicA(BaseGenerator):
    name = "cyc_a"
    domain = "test"
    version = "1.0.0"
    dependencies = ("cyc_b",)

    def generate(self, context: GenerationContext, rng: random.Random, *, derived_seed: int, **params: Any) -> GenerationResult:
        return GenerationResult(self.name, self.domain, self.version, derived_seed)


class _CyclicB(BaseGenerator):
    name = "cyc_b"
    domain = "test"
    version = "1.0.0"
    dependencies = ("cyc_a",)

    def generate(self, context: GenerationContext, rng: random.Random, *, derived_seed: int, **params: Any) -> GenerationResult:
        return GenerationResult(self.name, self.domain, self.version, derived_seed)


class TestProceduralGenerationFramework(unittest.TestCase):
    """Tests covering Context, SeedManager, BaseGenerator, Registry, Templates, and Provenance."""

    def test_step_2_1_generation_context_relational_helpers(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        ctx = GenerationContext(
            world=eng.world,
            seed_manager=eng.seed_manager,
            provenance=eng.provenance,
            canon_registry=eng.canon,
            canon_validator=eng.canon_validator,
            templates=eng.template_registry,
            simulation_year=eng.world.year,
        )

        s1 = eng.world.settlements[1]
        geo = ctx.get_geography_at(s1.x, s1.y)
        self.assertEqual(geo["biome"], s1.biome.value)
        self.assertGreater(geo["fertility"], 0.0)

        env = ctx.get_settlement_environment(s1.id, neighbor_radius=60.0)
        self.assertEqual(env["name"], "Riftfall Haven")
        self.assertEqual(env["race"], "Human")
        self.assertGreaterEqual(len(env["neighbors"]), 1)

        cul_ctx = ctx.get_culture_context(s1.id)
        self.assertEqual(cul_ctx["settlement_id"], s1.id)
        self.assertEqual(cul_ctx["biome"], s1.biome.value)
        self.assertIn("race:human", cul_ctx["canon_refs"])

        race_ctx = ctx.get_race_context("high_elf")
        self.assertEqual(race_ctx["race"], "Elf")
        self.assertEqual(race_ctx["canon_entity_id"], "race:high_elf")

        child = ctx.with_scope(parent_entities=("settlement:1",), parameters={"region_bias": "coastal"})
        self.assertEqual(child.parent_entities, ("settlement:1",))
        self.assertEqual(child.parameters["region_bias"], "coastal")

    def test_step_2_2_seed_manager_isolation_and_versioning(self) -> None:
        sm1 = DeterministicSeedManager(master_seed=101, worldgen_version="2.0.0")
        sm2 = DeterministicSeedManager(master_seed=101, worldgen_version="2.0.0")

        # Reproducible across independent instances
        s_geo_1, rng_geo_1 = sm1.rng_for("geography", "world_map", "1.0.0")
        s_geo_2, rng_geo_2 = sm2.rng_for("geography", "world_map", "1.0.0")
        self.assertEqual(s_geo_1, s_geo_2)
        self.assertEqual([rng_geo_1.random() for _ in range(5)], [rng_geo_2.random() for _ in range(5)])

        # Isolated streams: extra draws on geography MUST NOT affect cultures
        for _ in range(50):
            rng_geo_1.random()
        s_cul_1, rng_cul_1 = sm1.rng_for("cultures", "cultures", "1.0.0")
        s_cul_2, rng_cul_2 = sm2.rng_for("cultures", "cultures", "1.0.0")
        self.assertEqual(s_cul_1, s_cul_2)
        self.assertEqual(rng_cul_1.random(), rng_cul_2.random())
        self.assertNotEqual(s_geo_1, s_cul_1)

        # Versioning: changing generator_version or worldgen_version changes seed AND fingerprint
        fp_v1 = sm1.compute_fingerprint()
        sm_bumped_gen = DeterministicSeedManager(master_seed=101, worldgen_version="2.0.0")
        s_cul_v2, _ = sm_bumped_gen.rng_for("cultures", "cultures", "1.1.0")
        self.assertNotEqual(s_cul_1, s_cul_v2)
        self.assertFalse(sm_bumped_gen.is_compatible_with("2.0.0", fp_v1))

        sm_bumped_wg = DeterministicSeedManager(master_seed=101, worldgen_version="2.1.0")
        s_geo_wg2, _ = sm_bumped_wg.rng_for("geography", "world_map", "1.0.0")
        self.assertNotEqual(s_geo_1, s_geo_wg2)
        self.assertFalse(sm_bumped_wg.is_compatible_with("2.0.0", fp_v1))

    def test_step_2_3_and_2_4_base_generator_and_registry_dag(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=7, years=1))
        ctx = GenerationContext(
            world=eng.world,
            seed_manager=DeterministicSeedManager(master_seed=7),
            provenance=ProvenanceStore(),
            canon_registry=load_default_canon(),
            canon_validator=CanonValidator(load_default_canon()),
            templates=build_default_template_registry(),
            simulation_year=1,
        )

        reg = GeneratorRegistry()
        # Register child before parent to prove topological resolution ignores insertion order
        reg.register(_DummyChildGen())
        reg.register(_DummyRootGen())
        order = [g.name for g in reg.resolve_execution_order()]
        self.assertEqual(order, ["dummy_root", "dummy_child"])

        results = reg.run_pipeline(ctx)
        self.assertIn("dummy_root", results)
        self.assertIn("dummy_child", results)
        self.assertGreater(results["dummy_child"].outputs, results["dummy_root"].outputs)

        # Reverse parent-child provenance query works
        children = ctx.provenance.list_children("dummy_root:r1")
        self.assertEqual([c.record_key for c in children], ["dummy_child:c1"])

        # Circular dependency raises ValueError
        cyc_reg = GeneratorRegistry()
        cyc_reg.register(_CyclicA())
        cyc_reg.register(_CyclicB())
        with self.assertRaises(ValueError):
            cyc_reg.resolve_execution_order()

        # Default Year-0 registry resolves cleanly with all 14 adapters (including Phase 9 religion_magic)
        default_reg = build_default_generator_registry()
        default_order = [g.name for g in default_reg.resolve_execution_order()]
        self.assertEqual(len(default_order), 14)
        self.assertLess(default_order.index("geography"), default_order.index("settlements"))
        self.assertLess(default_order.index("settlements"), default_order.index("cultures"))
        self.assertLess(default_order.index("urban"), default_order.index("cultures"))
        self.assertLess(default_order.index("cultures"), default_order.index("civilizations"))
        self.assertLess(default_order.index("civilizations"), default_order.index("politics"))
        self.assertLess(default_order.index("politics"), default_order.index("religion_magic"))

    def test_step_2_5_templates_weighted_rules_mutators_and_json_roundtrip(self) -> None:
        tmpl_reg = build_default_template_registry()
        settle_tmpl = tmpl_reg.get("settlement:enclave_profile")
        self.assertIsNotNone(settle_tmpl)

        # Hard filter: Maritime Trade Hub requires COASTAL biome; forbidden in VOLCANIC
        volcanic_picks = [
            settle_tmpl.evaluate(random.Random(seed), {"biome": "VOLCANIC", "race": "Dwarf"})["civic_focus"]
            for seed in range(40)
        ]
        self.assertNotIn("Maritime Trade Hub", volcanic_picks)
        self.assertIn("Deep Forge Bastion", volcanic_picks)

        coastal_picks = [
            settle_tmpl.evaluate(random.Random(seed), {"biome": "COASTAL", "race": "Human"})["civic_focus"]
            for seed in range(60)
        ]
        self.assertIn("Maritime Trade Hub", coastal_picks)
        # Templates are guides, not static clones: multiple distinct outcomes & prosperities across seeds
        prosperities = {
            settle_tmpl.evaluate(random.Random(seed), {"biome": "COASTAL", "race": "Human"})["initial_prosperity"]
            for seed in range(20)
        }
        self.assertGreater(len(prosperities), 5)

        # Variation mutator hook modifies result organically without mutating template
        def _add_banner(out: dict[str, Any], rng: random.Random, facts: dict[str, Any]) -> dict[str, Any]:
            out["banner_color"] = rng.choice(("Azure", "Crimson", "Emerald"))
            return out

        varied = settle_tmpl.evaluate(random.Random(99), {"biome": "FOREST", "race": "Elf"}, mutators=[_add_banner])
        self.assertIn(varied["banner_color"], ("Azure", "Crimson", "Emerald"))

        # JSON save & reload round-trip
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "custom_templates.json"
            p.write_text(json.dumps({"templates": [settle_tmpl.to_dict()]}), encoding="utf-8")
            reloaded_reg = TemplateRegistry()
            loaded = reloaded_reg.load_from_json(p)
            self.assertEqual(len(loaded), 1)
            re_eval = loaded[0].evaluate(random.Random(42), {"biome": "COASTAL", "race": "Human"})
            orig_eval = settle_tmpl.evaluate(random.Random(42), {"biome": "COASTAL", "race": "Human"})
            self.assertEqual(re_eval, orig_eval)

    def test_step_2_6_provenance_engine_checkpoint_sqlite_and_cli(self) -> None:
        cfg = SimulationConfig(seed=42, years=30, snapshot_interval=10, worldgen_version="2.0.0")
        eng = SimulationEngine(cfg)

        # Verify provenance captured across Year-0 domains
        self.assertIsNotNone(eng.provenance.get("world_map", "primary"))
        s1_prov = eng.provenance.get("settlement", 1)
        self.assertIsNotNone(s1_prov)
        self.assertEqual(s1_prov.master_seed, 42)
        self.assertEqual(s1_prov.generator_name, "settlements")
        self.assertEqual(s1_prov.worldgen_version, "2.0.0")
        self.assertIn("anchor:riftfall_arrival", s1_prov.canon_refs)
        self.assertIn("world_map:primary", s1_prov.parent_entities)
        self.assertGreaterEqual(len(eng.provenance.list_by_type("culture")), 8)
        self.assertEqual(len(eng.provenance.list_by_type("deity")), 10)
        self.assertEqual(len(eng.provenance.list_by_type("ancient_civilization")), 4)

        # Checkpoint lossless roundtrip preserves provenance & seed_manager
        eng.initialize()
        for _ in range(15):
            eng.step_year()
        blob = serialize_engine_state(eng.export_state())
        restored = SimulationEngine.from_state(deserialize_engine_state(blob))
        self.assertEqual(len(restored.provenance.records), len(eng.provenance.records))
        self.assertEqual(restored.worldgen_fingerprint, eng.worldgen_fingerprint)
        self.assertEqual(restored.seed_manager.generator_versions, eng.seed_manager.generator_versions)

        for _ in range(15):
            eng.step_year()
            restored.step_year()
        r1 = eng.finalize()
        r2 = restored.finalize()
        self.assertEqual(r1.stats["worldgen_fingerprint"], r2.stats["worldgen_fingerprint"])
        self.assertEqual(r1.stats["final_population"], r2.stats["final_population"])
        self.assertEqual(len(r1.events), len(r2.events))

        # SQLite + Web JSON + CLI `simworld provenance`
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "phase2_prov.db"
            web_path = Path(tmp) / "phase2_web.json"
            save_simulation(r1, db_path, export_jsonl=False)
            export_web_json(r1, web_path)

            all_prov = load_provenance(db_path)
            self.assertEqual(len(all_prov), len(eng.provenance.records))
            cul_prov = load_provenance(db_path, entity_type="culture")
            self.assertGreaterEqual(len(cul_prov), 8)

            wg_meta = load_worldgen_meta(db_path)
            self.assertEqual(wg_meta["worldgen_version"], "2.0.0")
            self.assertEqual(wg_meta["worldgen_fingerprint"], eng.worldgen_fingerprint)
            self.assertIn("geography", wg_meta["generator_versions"])

            web_data = json.loads(web_path.read_text(encoding="utf-8"))
            self.assertIn("provenance", web_data["metadata"])
            self.assertEqual(web_data["metadata"]["provenance"]["recordsCount"], len(all_prov))

            buf = StringIO()
            with patch("sys.stdout", buf):
                rc = cli_main(["provenance", str(db_path), "--type", "settlement", "--limit", "10"])
            self.assertEqual(rc, 0)
            out_text = buf.getvalue()
            self.assertIn("GENERATION PROVENANCE", out_text)
            self.assertIn("settlement:1", out_text)
            self.assertIn("anchor:riftfall_arrival", out_text)


if __name__ == "__main__":
    unittest.main()
