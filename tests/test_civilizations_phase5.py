"""Phase 5 — Settlement & Civilization Generation tests (Steps 5.1 through 5.6 + Persistence/SQLite/Web JSON/CLI)."""

from __future__ import annotations

from io import StringIO
import json
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

from simworld.civilizations import (
    CivilizationValidator,
    SPECIALIZATION_CATALOG,
    SettlementSpecialization,
    assign_settlement_identity_and_specialization,
    evaluate_faction_polity,
    generate_specialized_settlement_name,
    get_settlement_specialization_arcane_bonus,
    get_settlement_specialization_defense_bonus,
    get_settlement_specialization_food_bonus,
    realign_degraded_specializations_5y,
    score_settlement_tile,
)
from simworld.cli import main as cli_main
from simworld.config import SimulationConfig
from simworld.diplomacy import format_faction_name, sync_factions_and_tiers
from simworld.ecology import get_eco_zone
from simworld.engine import SimulationEngine
from simworld.models import Biome, FactionTier
from simworld.persistence import deserialize_engine_state, serialize_engine_state
from simworld.storage import (
    export_web_json,
    load_civilization_validations,
    load_civilizations_summary,
    load_urban_districts,
    save_simulation,
)
from simworld.urban import (
    construct_building,
    damage_buildings_on_sack,
    evaluate_urban_tier_transition,
    generate_or_sync_urban_layout,
)
from simworld.world_map import Landform, MapTile


def _make_tile(
    x: int,
    y: int,
    biome: Biome,
    *,
    base_food_yield: float = 1.0,
    base_defense: float = 1.2,
    mineral_richness: float = 0.25,
    disaster_risk: float = 0.05,
    is_danger_zone: bool = False,
    carrying_capacity: int = 5000,
    landform: Landform = Landform.PLAIN,
    river_id: int | None = None,
    is_delta: bool = False,
    resources: dict[str, float] | None = None,
) -> MapTile:
    return MapTile(
        x=x,
        y=y,
        biome=biome,
        base_food_yield=base_food_yield,
        base_defense=base_defense,
        mineral_richness=mineral_richness,
        disaster_risk=disaster_risk,
        is_danger_zone=is_danger_zone,
        carrying_capacity=carrying_capacity,
        landform=landform,
        river_id=river_id,
        is_delta=is_delta,
        resources=resources or {},
    )


class TestPhase5SettlementsAndCivilizations(unittest.TestCase):
    def test_step_5_1_six_factor_settlement_placement(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        wm = w.world_map
        assert wm is not None

        # Every Year-0 settlement must carry a complete 6-factor PlacementScore dict
        expected_keys = {
            "water",
            "fertile_land",
            "resources",
            "trade_accessibility",
            "terrain",
            "defensive_advantage",
            "total",
        }
        for s in w.living_settlements():
            self.assertEqual(set(s.placement_scores.keys()), expected_keys)
            self.assertGreater(s.placement_scores["total"], 0.0)
            for val in s.placement_scores.values():
                self.assertGreaterEqual(val, 0.0)
                self.assertLessEqual(val, 1.0)

        # Synthetic tile comparison: lush river-delta fertile valley vs ocean vs fortified mountain
        ocean_tile = _make_tile(0, 0, Biome.OCEAN, carrying_capacity=0)
        ocean_ps = score_settlement_tile(wm, ocean_tile, "human")
        self.assertEqual(ocean_ps.total, 0.0)

        river_valley = _make_tile(
            10,
            10,
            Biome.PLAINS,
            base_food_yield=1.30,
            base_defense=1.5,
            carrying_capacity=8000,
            landform=Landform.VALLEY,
            river_id=1,
            is_delta=True,
            resources={"fertile_soil": 0.90, "iron": 0.40},
        )
        mountain_crag = _make_tile(
            20,
            20,
            Biome.UNDERGROUND,
            base_food_yield=0.80,
            base_defense=3.8,
            mineral_richness=0.90,
            carrying_capacity=5000,
            landform=Landform.MOUNTAIN,
            resources={"iron": 0.85, "coal": 0.70},
        )
        rv_ps = score_settlement_tile(wm, river_valley, "human")
        mc_ps = score_settlement_tile(wm, mountain_crag, "mountain_dwarf")
        self.assertGreater(rv_ps.water, 0.60)
        self.assertGreater(rv_ps.fertile_land, 0.70)
        self.assertGreater(rv_ps.trade_accessibility, 0.60)
        self.assertGreater(mc_ps.defensive_advantage, rv_ps.defensive_advantage)
        self.assertGreater(mc_ps.resources, 0.65)

    def test_step_5_2_and_5_3_settlement_identity_and_specialization(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        wm = w.world_map
        assert wm is not None

        # Verify all 9 identity pillars are populated on Year-0 settlements
        for s in w.living_settlements():
            self.assertTrue(bool(s.name))
            self.assertGreaterEqual(s.founded_year, 1)
            self.assertGreater(s.population, 0)
            self.assertIsNotNone(s.culture_id)
            self.assertTrue(bool(s.race))
            self.assertIsNotNone(s.dominant_faith_id)
            self.assertIn(s.specialization, SPECIALIZATION_CATALOG)
            self.assertTrue(bool(s.economy_type))
            self.assertTrue(bool(s.government_type))
            self.assertTrue(bool(s.architecture_style))

        # Test deterministic resource-matched specializations & active O(1) bonuses
        s1 = w.settlements[1]
        timber_tile = _make_tile(
            12, 12, Biome.FOREST, carrying_capacity=4000, resources={"timber": 0.92}
        )
        s1.biome = Biome.FOREST
        s1.ley_flux = 0.05
        s1.has_academy = False
        sp = assign_settlement_identity_and_specialization(w, s1, timber_tile)
        self.assertEqual(sp, SettlementSpecialization.TIMBER)
        self.assertGreater(get_settlement_specialization_defense_bonus(s1), 0.0)

        metal_tile = _make_tile(
            13, 13, Biome.VOLCANIC, carrying_capacity=3500, mineral_richness=0.85,
            resources={"iron": 0.90, "coal": 0.80}
        )
        s1.biome = Biome.VOLCANIC
        sp = assign_settlement_identity_and_specialization(w, s1, metal_tile)
        self.assertEqual(sp, SettlementSpecialization.METALLURGY)

        maritime_tile = _make_tile(
            14, 14, Biome.COASTAL, carrying_capacity=5000, is_delta=True, resources={"fertile_soil": 0.30}
        )
        s1.biome = Biome.COASTAL
        sp = assign_settlement_identity_and_specialization(w, s1, maritime_tile)
        self.assertEqual(sp, SettlementSpecialization.MARITIME_TRADE)
        self.assertGreater(get_settlement_specialization_food_bonus(s1), 0.0)

        agri_tile = _make_tile(
            15, 15, Biome.PLAINS, base_food_yield=1.35, carrying_capacity=7000, resources={"fertile_soil": 0.95}
        )
        s1.biome = Biome.PLAINS
        sp = assign_settlement_identity_and_specialization(w, s1, agri_tile)
        self.assertEqual(sp, SettlementSpecialization.AGRICULTURE)
        self.assertGreaterEqual(get_settlement_specialization_food_bonus(s1), 0.14)

        arcane_tile = _make_tile(
            16, 16, Biome.PLAINS, carrying_capacity=4000, resources={"magical_minerals": 0.95}
        )
        s1.ley_flux = 0.85
        s1.has_academy = True
        sp = assign_settlement_identity_and_specialization(w, s1, arcane_tile)
        self.assertEqual(sp, SettlementSpecialization.MAGICAL_RESEARCH)
        self.assertGreater(get_settlement_specialization_arcane_bonus(s1), 0.10)

        # Thematic naming produces distinct names per specialization
        themed_name = generate_specialized_settlement_name("METALLURGY", Biome.VOLCANIC, random.Random(7), set())
        self.assertTrue(len(themed_name) >= 5)

    def test_step_5_4_five_polity_civilization_formation(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        living = sorted(w.living_settlements(), key=lambda st: st.id)
        self.assertGreaterEqual(len(living), 6)

        # 1. City-State (single settlement)
        f1 = w.factions[living[0].faction_id]
        tier, gov, _ = evaluate_faction_polity(w, f1, [living[0]])
        self.assertEqual(tier, FactionTier.CITY_STATE)
        self.assertIn("Free City of", format_faction_name(living[0].name, f1.ruling_house, tier))

        # 2. Merchant Republic (2 coastal maritime settlements with harbor/market)
        t_a, t_b = living[0], living[1]
        t_a.biome = Biome.COASTAL
        t_b.biome = Biome.COASTAL
        t_a.specialization = "MARITIME_TRADE"
        t_b.specialization = "MARITIME_TRADE"
        t_a.buildings.add("harbor")
        t_a.population = 900
        t_b.population = 700
        f1.ideology = "Mercantile"
        tier, gov, _ = evaluate_faction_polity(w, f1, [t_a, t_b])
        self.assertEqual(tier, FactionTier.MERCHANT_REPUBLIC)
        self.assertEqual(gov, "Grand Merchant Senate")
        self.assertIn("Merchant Republic of", format_faction_name(t_a.name, f1.ruling_house, tier))

        # 3. Tribal Confederation (2 low-tech non-City frontier/pastoral settlements)
        t_c, t_d = living[2], living[3]
        t_c.biome = Biome.TUNDRA
        t_d.biome = Biome.TUNDRA
        t_c.specialization = "PASTORAL"
        t_d.specialization = "PASTORAL"
        t_c.urban_tier = "Village"
        t_d.urban_tier = "Hamlet"
        t_c.tech_level = 1.4
        t_d.tech_level = 1.2
        t_c.buildings.clear()
        t_d.buildings.clear()
        f_tr = w.factions[t_c.faction_id]
        f_tr.ideology = "Expansionist"
        tier, gov, _ = evaluate_faction_polity(w, f_tr, [t_c, t_d])
        self.assertEqual(tier, FactionTier.TRIBAL_CONFEDERATION)
        self.assertEqual(gov, "Council of Clan Chieftains")
        self.assertIn("Tribal Confederation", format_faction_name(t_c.name, f_tr.ruling_house, tier))

        # 4. Kingdom (2 urbanized settled agrarian settlements with tech >= 3.5)
        t_c.biome = Biome.PLAINS
        t_d.biome = Biome.PLAINS
        t_c.specialization = "AGRICULTURE"
        t_d.specialization = "AGRICULTURE"
        t_c.urban_tier = "City"
        t_c.tech_level = 4.2
        t_d.tech_level = 3.8
        t_c.population = 3200
        t_d.population = 1200
        tier, gov, _ = evaluate_faction_polity(w, f_tr, [t_c, t_d])
        self.assertEqual(tier, FactionTier.KINGDOM)
        self.assertIn("Kingdom of", format_faction_name(t_c.name, f_tr.ruling_house, tier))

        # 5. Empire (>= 5 settlements with valid population & sustenance)
        emp_towns = living[:5]
        for st in emp_towns:
            st.faction_id = f_tr.id
            st.population = max(st.population, 400)
            st.food = max(st.food, 600.0)
        sync_factions_and_tiers(w, eng._emit)
        self.assertEqual(f_tr.tier, FactionTier.EMPIRE)
        self.assertIn("Empire", f_tr.name)

    def test_step_5_5_dynamic_urban_layout_and_districts(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        s = w.settlements[1]

        # Year-0 layout exists and population shares normalize to ~1.0
        self.assertTrue(bool(s.urban_layout_pattern))
        self.assertGreaterEqual(len(s.urban_districts), 1)
        self.assertAlmostEqual(sum(d.population_share for d in s.urban_districts), 1.0, places=2)

        # Upgrading Hamlet -> City expands district count & adds High Citadel
        base_cnt = len(s.urban_districts)
        s.population = 3500
        evaluate_urban_tier_transition(w, s, emit=eng._emit)
        self.assertEqual(s.urban_tier, "City")
        self.assertGreater(len(s.urban_districts), base_cnt)
        self.assertTrue(any(d.district_type == "CITADEL" for d in s.urban_districts))

        # Constructing core buildings syncs linked districts automatically
        self.assertTrue(construct_building(w, s, "market", emit=eng._emit))
        self.assertTrue(construct_building(w, s, "barracks", emit=eng._emit))
        self.assertTrue(any(d.linked_core_building == "market" for d in s.urban_districts))
        self.assertTrue(any(d.linked_core_building == "barracks" for d in s.urban_districts))
        self.assertAlmostEqual(sum(d.population_share for d in s.urban_districts), 1.0, places=2)

        # Sacking damages urban layout districts cleanly
        sacked = None
        for seed_i in range(40):
            sacked = damage_buildings_on_sack(w, s, "test siege", random.Random(seed_i), eng._emit)
            if sacked is not None:
                break
        self.assertIsNotNone(sacked)
        self.assertTrue(any(d.damaged for d in s.urban_districts))

    def test_step_5_6_civilization_identity_validation(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        wm = w.world_map
        assert wm is not None

        # 1. Placement validation rejects OCEAN and zero-carrying-capacity tiles
        ocean_issues = CivilizationValidator.validate_settlement_placement(
            wm, _make_tile(0, 0, Biome.OCEAN, carrying_capacity=0), "human"
        )
        self.assertTrue(any(i.code == "UNVIABLE_OCEAN_TILE" for i in ocean_issues))

        # 2. Polity validation blocks Merchant Republic without trade access and Empire without settlements/pop
        landlocked = next(s for s in w.living_settlements() if s.biome not in (Biome.COASTAL, Biome.FOREST))
        landlocked.biome = Biome.VOLCANIC
        landlocked.specialization = "FORTRESS_BASTION"
        landlocked.buildings.clear()
        # Move temporarily to a riverless inland tile if needed
        inland_tile = next(
            (t for t in wm.tiles if t.biome == Biome.VOLCANIC and t.river_id is None and not t.is_delta and not t.is_lake),
            None,
        )
        if inland_tile is not None:
            landlocked.x = float(inland_tile.x)
            landlocked.y = float(inland_tile.y)
        fac = w.factions[landlocked.faction_id]
        mr_issues = CivilizationValidator.validate_civilization_formation(
            w, fac, FactionTier.MERCHANT_REPUBLIC, [landlocked]
        )
        self.assertTrue(any(i.severity == "ERROR" for i in mr_issues))

        emp_issues = CivilizationValidator.validate_civilization_formation(
            w, fac, FactionTier.EMPIRE, [landlocked]
        )
        self.assertTrue(any(i.code == "EMPIRE_TOO_FEW_SETTLEMENTS" for i in emp_issues))

        # 3. Specialization validation & deterministic realignment on degraded canopy / missing arcane support
        forest_s = next(s for s in w.living_settlements() if s.biome == Biome.FOREST)
        forest_s.specialization = "TIMBER"
        ez = get_eco_zone(w, forest_s.x, forest_s.y, Biome.FOREST)
        assert ez is not None
        ez.canopy_cover = 12.0  # Severely deforested!
        sp_issues = CivilizationValidator.validate_settlement_specialization(w, forest_s)
        self.assertTrue(any(i.code == "UNSUPPORTED_TIMBER_SPEC" for i in sp_issues))

        w.year = 205
        shifted = realign_degraded_specializations_5y(w, random.Random(3), eng._emit)
        self.assertGreaterEqual(shifted, 1)
        self.assertNotEqual(forest_s.specialization, "TIMBER")
        self.assertTrue(any(e.event_type == "SPECIALIZATION_SHIFTED" for e in eng.events))

        # 4. Fresh default world validates cleanly
        clean_eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        report = CivilizationValidator.validate_world_civilizations(clean_eng.world)
        self.assertTrue(report.valid, f"Fresh world validation failed: {report.issues}")

    def test_checkpoint_sqlite_web_json_and_cli_civilizations(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=30, snapshot_interval=10))
        eng.initialize()
        for _ in range(15):
            eng.step_year()

        # Lossless checkpoint preserves Phase 5 identity, districts, and polity fields
        blob = serialize_engine_state(eng.export_state())
        restored = SimulationEngine.from_state(deserialize_engine_state(blob))
        s1_orig = eng.world.settlements[1]
        s1_rest = restored.world.settlements[1]
        self.assertEqual(s1_orig.specialization, s1_rest.specialization)
        self.assertEqual(s1_orig.urban_layout_pattern, s1_rest.urban_layout_pattern)
        self.assertEqual(len(s1_orig.urban_districts), len(s1_rest.urban_districts))
        self.assertEqual(s1_orig.placement_scores, s1_rest.placement_scores)

        for _ in range(15):
            eng.step_year()
            restored.step_year()
        r1 = eng.finalize()
        r2 = restored.finalize()
        self.assertEqual(r1.stats["final_population"], r2.stats["final_population"])
        self.assertEqual(len(r1.events), len(r2.events))

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "phase5_civ.db"
            web_path = Path(tmp) / "phase5_web.json"
            save_simulation(r1, db_path, export_jsonl=False)
            export_web_json(r1, web_path)

            districts = load_urban_districts(db_path)
            self.assertGreater(len(districts), 0)
            validations = load_civilization_validations(db_path)
            self.assertIsInstance(validations, list)
            summary = load_civilizations_summary(db_path)
            self.assertGreater(len(summary["factions"]), 0)
            self.assertGreater(len(summary["settlements"]), 0)

            web_data = json.loads(web_path.read_text(encoding="utf-8"))
            self.assertIn("civilizations", web_data["metadata"])
            self.assertGreater(web_data["metadata"]["civilizations"]["totalUrbanDistricts"], 0)
            self.assertGreater(len(web_data["metadata"]["civilizations"]["livingSettlementIdentities"]), 0)

            buf = StringIO()
            with patch("sys.stdout", buf):
                rc = cli_main(["civilizations", str(db_path)])
            self.assertEqual(rc, 0)
            out_txt = buf.getvalue()
            self.assertIn("=== CIVILIZATIONS & SETTLEMENTS", out_txt)
            self.assertIn("Living Settlements:", out_txt)


if __name__ == "__main__":
    unittest.main()
