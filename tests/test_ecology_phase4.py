"""Comprehensive tests for Phase 4 Ecology, Flora & Fauna Generation (Steps 4.1 - 4.5)."""

from __future__ import annotations

import json
import random
import tempfile
import unittest
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from simworld.canon import CanonEntityType, CanonValidator, load_default_canon
from simworld.cli import main as cli_main
from simworld.config import SimulationConfig
from simworld.ecology import (
    ECOLOGY_CONFIG,
    apply_climate_shift_to_ecosystems,
    apply_disaster_to_ecology,
    deplete_zone_flora_from_disaster,
    get_eco_zone,
    update_ecology,
)
from simworld.engine import SimulationEngine
from simworld.knowledge import recompute_settlement_derived_stats
from simworld.models import Biome, WildMagicZone
from simworld.persistence import deserialize_engine_state, serialize_engine_state
from simworld.species import (
    FoodWebRelation,
    SPECIES_BY_NAME,
    SPECIES_REGISTRY,
    SpeciesCategory,
    SpeciesSpec,
    TrophicRole,
    load_default_species_registry,
)
from simworld.storage import (
    export_web_json,
    load_eco_zones,
    load_species_catalog,
    save_simulation,
)


class TestPhase4EcologyFloraFauna(unittest.TestCase):
    """Tests covering Species Database, Habitat Requirements, Distribution, Food Chains, and Ecological Evolution."""

    def test_step_4_1_species_database_categories_roles_and_canon_protection(self) -> None:
        all_sp = SPECIES_REGISTRY.list_species()
        self.assertGreaterEqual(len(all_sp), 45)

        # Every requested category & trophic role must be populated
        for cat in (SpeciesCategory.FLORA, SpeciesCategory.FAUNA, SpeciesCategory.MAGICAL_CREATURE):
            self.assertGreater(len(SPECIES_REGISTRY.list_species(category=cat)), 0)
        for role in (
            TrophicRole.PRODUCER,
            TrophicRole.HERBIVORE,
            TrophicRole.OMNIVORE,
            TrophicRole.PREDATOR,
            TrophicRole.APEX_PREDATOR,
        ):
            self.assertGreater(len(SPECIES_REGISTRY.list_species(trophic_role=role)), 0)

        # Every established canonical species from ecology.json MUST be registered as canonical=True
        for bspec in ECOLOGY_CONFIG.values():
            for sp_name in bspec.flora + bspec.livestock + bspec.apex:
                sp = SPECIES_REGISTRY.find_by_name(sp_name)
                self.assertIsNotNone(sp, f"Missing canonical species '{sp_name}' from SpeciesRegistry")
                assert sp is not None
                self.assertTrue(sp.canonical, f"Species '{sp_name}' must be marked canonical=True")

        # SpeciesRegistry protects canonical species from unauthorized overwrite
        fresh = load_default_species_registry()
        duskwood = fresh.get("duskwood")
        assert duskwood is not None
        with self.assertRaises(ValueError):
            fresh.register(
                SpeciesSpec(
                    id="duskwood",
                    name="Corrupted Duskwood",
                    category=SpeciesCategory.FLORA,
                    trophic_role=TrophicRole.PRODUCER,
                    habitat=duskwood.habitat,
                    canonical=False,
                )
            )

        # CanonRegistry auto-bootstraps all canonical species as immutable CanonEntityType.SPECIES
        canon = load_default_canon()
        canon_species = canon.list_entities(CanonEntityType.SPECIES)
        self.assertGreaterEqual(len(canon_species), 34)
        self.assertTrue(canon.is_immutable("species:true_dragons"))
        val_res = CanonValidator(canon).validate_species("true_dragons", "True Dragons")
        self.assertFalse(val_res.valid)
        self.assertEqual(val_res.violations[0].code, "CANON_SPECIES_IMMUTABLE")

    def test_step_4_2_and_4_3_habitat_requirements_and_ecosystem_distribution(self) -> None:
        remorhaz = SPECIES_BY_NAME["Remorhaz"]
        duskwood = SPECIES_BY_NAME["Duskwood"]
        firelichen = SPECIES_BY_NAME["Firelichen"]

        # Remorhaz thrives in cold tundra, fails in hot volcanic biome
        self.assertGreater(
            remorhaz.habitat.evaluate_suitability(biome="TUNDRA", landform="PLATEAU", temperature=-5.0, rainfall=0.35, humidity=0.40, elevation=0.60),
            0.7,
        )
        self.assertEqual(
            remorhaz.habitat.evaluate_suitability(biome="VOLCANIC", landform="MOUNTAIN", temperature=30.0, rainfall=0.20, humidity=0.20, elevation=0.80),
            0.0,
        )
        # Duskwood prefers humid forests with timber
        self.assertGreater(
            duskwood.habitat.evaluate_suitability(biome="FOREST", landform="VALLEY", temperature=14.0, rainfall=0.65, humidity=0.65, elevation=0.40, resources={"timber": 0.8}),
            0.8,
        )
        # Firelichen thrives in hot volcanic terrain
        self.assertGreater(
            firelichen.habitat.evaluate_suitability(biome="VOLCANIC", landform="MOUNTAIN", temperature=26.0, rainfall=0.25, humidity=0.25, elevation=0.80),
            0.8,
        )

        # SimulationEngine Year-0 distribution populates EcoZone.species_populations synced with apex_populations
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        self.assertEqual(eng.seed_manager.generator_versions["eco_zones"], "2.0.0")
        self.assertGreaterEqual(len(eng.world.eco_zones), 18)

        for zone in eng.world.eco_zones.values():
            self.assertGreater(len(zone.species_populations), 0)
            for apex_name, apex_pop in zone.apex_populations.items():
                self.assertIn(apex_name, zone.species_populations)
                self.assertEqual(zone.species_populations[apex_name], apex_pop)

    def test_step_4_4_food_chains_predator_prey_herbivory_competition_resource_dependency(self) -> None:
        # Verify all 4 FoodWebRelation edge types are represented in the registry
        for rel in (
            FoodWebRelation.PREYS_ON,
            FoodWebRelation.GRAZES_ON,
            FoodWebRelation.COMPETES_WITH,
            FoodWebRelation.DEPENDS_ON_RESOURCE,
        ):
            self.assertGreater(len(SPECIES_REGISTRY.food_web_links(relation=rel)), 0)

        # Predator-Prey dynamic test: starve a predator by collapsing its prey vs healthy prey
        eng_starve = SimulationEngine(SimulationConfig(seed=42, years=1))
        eng_fed = SimulationEngine(SimulationConfig(seed=42, years=1))

        forest_id = next(z.id for z in eng_starve.world.eco_zones.values() if z.biome == Biome.FOREST)
        z_starve = eng_starve.world.eco_zones[forest_id]
        z_fed = eng_fed.world.eco_zones[forest_id]

        # Seed identical Owlbear + Timber Wolf populations; collapse prey in z_starve, boost prey in z_fed
        z_starve.species_populations["Timber Wolf"] = 60.0
        z_fed.species_populations["Timber Wolf"] = 60.0
        for prey in ("Giant Elk", "Ironback Boar", "Horses", "Woodland Badger"):
            z_starve.species_populations[prey] = 4.0
            z_fed.species_populations[prey] = 85.0

        for yr in (5, 10, 15, 20):
            eng_starve.world.year = yr
            eng_fed.world.year = yr
            update_ecology(
                eng_starve.world, random.Random(yr), eng_starve._emit, eng_starve._destroy_settlement, recompute_settlement_derived_stats
            )
            update_ecology(
                eng_fed.world, random.Random(yr), eng_fed._emit, eng_fed._destroy_settlement, recompute_settlement_derived_stats
            )

        self.assertLess(
            z_starve.species_populations["Timber Wolf"],
            z_fed.species_populations["Timber Wolf"],
            "Prey scarcity must depress predator population via the food chain",
        )

    def test_step_4_5_ecological_evolution_all_six_pressures(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        forest_s = next(s for s in w.settlements.values() if s.biome == Biome.FOREST)
        fz = get_eco_zone(w, forest_s.x, forest_s.y, Biome.FOREST)
        assert fz is not None

        # 1. Deforestation from dense urban forest settlement
        forest_s.population = 9000
        forest_s.urban_tier = "City"
        fz.canopy_cover = 37.0
        w.year = 200
        update_ecology(w, random.Random(1), eng._emit, eng._destroy_settlement, recompute_settlement_derived_stats)
        self.assertLess(fz.canopy_cover, 35.0)
        self.assertTrue(any(e.event_type == "DEFORESTATION_CRISIS" for e in eng.events))

        # 2. Climate change shock (Ash Winter Blight)
        affected = apply_climate_shift_to_ecosystems(w, -6.5, cause="Ash Winter Blight", emit=eng._emit)
        self.assertGreater(affected, 0)
        self.assertLessEqual(fz.climate_temp_offset, -5.0)
        self.assertTrue(any(e.event_type == "CLIMATE_SHIFT_STRESS" for e in eng.events))

        # 3. Natural disasters (dragonfire / plague)
        canopy_before = fz.canopy_cover
        deplete_zone_flora_from_disaster(w, forest_s, amount=15.0)
        self.assertLess(fz.canopy_cover, canopy_before)
        apply_disaster_to_ecology(w, forest_s, "plague", severity=14.0)

        # 4. Magical contamination from active WildMagicZone -> Aether Wisp surge & MAGICAL_MUTATION
        plains_z = next(z for z in w.eco_zones.values() if z.biome == Biome.PLAINS)
        wid = w.allocate_wmz_id()
        w.wild_magic_zones[wid] = WildMagicZone(
            id=wid,
            x=plains_z.center_x,
            y=plains_z.center_y,
            radius=8.0,
            created_year=200,
            expires_year=350,
            origin_name="Test Arcane Rift",
            active=True,
        )
        plains_z.magical_contamination = 28.0
        plains_z.last_eco_event_year = -200
        w.year = 205
        update_ecology(w, random.Random(2), eng._emit, eng._destroy_settlement, recompute_settlement_derived_stats)
        self.assertGreaterEqual(plains_z.magical_contamination, 35.0)
        self.assertIn("Aether Wisp", plains_z.species_populations)
        self.assertTrue(any(e.event_type == "MAGICAL_MUTATION" for e in eng.events))

        # 5. Species Migration out of high-stress zone into hospitable neighboring EcoZone
        # Find two same-biome EcoZones within 28 tiles (or compatible habitats)
        zones = sorted(w.eco_zones.values(), key=lambda z: z.id)
        pair = None
        for za in zones:
            for zb in zones:
                if za.id != zb.id and za.biome == zb.biome:
                    if (za.center_x - zb.center_x) ** 2 + (za.center_y - zb.center_y) ** 2 <= 28.0 ** 2:
                        pair = (za, zb)
                        break
            if pair is not None:
                break
        self.assertIsNotNone(pair)
        assert pair is not None
        src_z, dst_z = pair
        src_z.canopy_cover = 10.0
        src_z.resource_abundance = 8.0
        src_z.climate_temp_offset = -7.5
        src_z.magical_contamination = 45.0
        src_z.last_eco_event_year = -200
        dst_z.climate_temp_offset = 0.0
        dst_z.magical_contamination = 0.0
        dst_z.ecological_stress = 0.0
        dst_z.resource_abundance = 90.0
        migrated = False
        for try_seed in range(30):
            w.year = 210 + try_seed * 5
            src_z.resource_abundance = 8.0
            src_z.climate_temp_offset = -7.5
            src_z.magical_contamination = 45.0
            src_z.last_eco_event_year = -200
            dst_z.climate_temp_offset = 0.0
            dst_z.magical_contamination = 0.0
            dst_z.resource_abundance = 90.0
            before_ev = len(eng.events)
            update_ecology(w, random.Random(try_seed), eng._emit, eng._destroy_settlement, recompute_settlement_derived_stats)
            if any(e.event_type == "SPECIES_MIGRATION" for e in eng.events[before_ev:]):
                migrated = True
                break
        self.assertTrue(migrated, "Expected severely stressed EcoZone to trigger SPECIES_MIGRATION")

    def test_checkpoint_sqlite_web_json_and_cli_ecology(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=30, snapshot_interval=10))
        eng.initialize()
        for _ in range(15):
            eng.step_year()

        # Lossless checkpoint preserves species_populations & ecological evolution fields
        blob = serialize_engine_state(eng.export_state())
        restored = SimulationEngine.from_state(deserialize_engine_state(blob))
        self.assertEqual(len(restored.world.eco_zones), len(eng.world.eco_zones))
        first_zid = sorted(eng.world.eco_zones.keys())[0]
        self.assertEqual(
            restored.world.eco_zones[first_zid].species_populations,
            eng.world.eco_zones[first_zid].species_populations,
        )

        for _ in range(15):
            eng.step_year()
            restored.step_year()
        r1 = eng.finalize()
        r2 = restored.finalize()
        self.assertEqual(r1.stats["final_population"], r2.stats["final_population"])
        self.assertEqual(len(r1.events), len(r2.events))

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "phase4_eco.db"
            web_path = Path(tmp) / "phase4_web.json"
            save_simulation(r1, db_path, export_jsonl=False)
            export_web_json(r1, web_path)

            sp_rows = load_species_catalog(db_path)
            self.assertGreaterEqual(len(sp_rows), 45)
            flora_rows = load_species_catalog(db_path, category="FLORA")
            self.assertGreater(len(flora_rows), 10)
            ez_rows = load_eco_zones(db_path)
            self.assertEqual(len(ez_rows), len(eng.world.eco_zones))
            self.assertGreater(len(ez_rows[0]["species_populations"]), 0)

            web_data = json.loads(web_path.read_text(encoding="utf-8"))
            self.assertIn("ecology", web_data["metadata"])
            self.assertEqual(web_data["metadata"]["ecology"]["ecoZonesCount"], len(ez_rows))

            buf = StringIO()
            with patch("sys.stdout", buf):
                rc = cli_main(["ecology", str(db_path)])
            self.assertEqual(rc, 0)
            out_text = buf.getvalue()
            self.assertIn("ECOLOGY & SPECIES DATABASE", out_text)
            self.assertIn("Trophic Roles:", out_text)
            self.assertIn("EcoZones:", out_text)


if __name__ == "__main__":
    unittest.main()
