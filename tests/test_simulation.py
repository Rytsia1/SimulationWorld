"""Unit tests verifying determinism, core rules, storage, extractor, and performance."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from simworld.engine import SimulationConfig, SimulationEngine  # noqa: E402
from simworld.extractor import format_chronicle, trace_lineage  # noqa: E402
from simworld.storage import load_events, load_run_meta, save_simulation  # noqa: E402
import visualize  # noqa: E402


class SimulationTests(unittest.TestCase):
    def test_determinism_identical_runs(self) -> None:
        cfg = SimulationConfig(seed=1337, years=600, snapshot_interval=10)
        res1 = SimulationEngine(cfg).run()
        res2 = SimulationEngine(cfg).run()

        self.assertEqual(res1.outcome, res2.outcome)
        self.assertEqual(res1.years_simulated, res2.years_simulated)
        self.assertEqual(res1.world.total_population(), res2.world.total_population())
        self.assertEqual(len(res1.events), len(res2.events))
        self.assertEqual(
            [(e.year, e.event_type, e.impact_score, e.summary) for e in res1.events],
            [(e.year, e.event_type, e.impact_score, e.summary) for e in res2.events],
        )

    def test_dragon_migration_runs_every_60_years(self) -> None:
        res = SimulationEngine(SimulationConfig(seed=42, years=300)).run()
        migration_years = [
            e.year for e in res.events if e.event_type == "DRAGON_MIGRATION"
        ]
        self.assertEqual(migration_years, [60, 120, 180, 240, 300])

    def test_storage_sqlite_and_jsonl_roundtrip_and_visualizer(self) -> None:
        res = SimulationEngine(SimulationConfig(seed=7, years=500, snapshot_interval=10)).run()
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test_run.db"
            saved_db, saved_jsonl = save_simulation(res, db_path, export_jsonl=True)
            self.assertTrue(saved_db.exists())
            self.assertIsNotNone(saved_jsonl)
            assert saved_jsonl is not None
            self.assertTrue(saved_jsonl.exists())

            meta = load_run_meta(saved_db)
            self.assertEqual(meta["seed"], 7)

            major = load_events(saved_db, min_impact=7)
            self.assertTrue(all(e["impact_score"] >= 7 for e in major))

            jsonl_lines = saved_jsonl.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(jsonl_lines), len(res.events))
            first_obj = json.loads(jsonl_lines[0])
            self.assertEqual(first_obj["event_type"], "HUMAN_ARRIVAL")

            chronicle = format_chronicle(saved_db, min_impact=7)
            self.assertIn("CHRONICLE OF THE DRAGON CONTINENT", chronicle)

            lineage = trace_lineage(saved_db)
            self.assertIn("DYNASTY LINEAGE REPORT", lineage)

            html_out = Path(tmp) / "report.html"
            visualize.render_html_report(saved_db, html_out)
            html_text = html_out.read_text(encoding="utf-8")
            self.assertIn("<svg", html_text)
            self.assertIn("Dragon Continent History", html_text)

    def test_10000_year_performance_budget(self) -> None:
        res = SimulationEngine(SimulationConfig(seed=42, years=10_000, snapshot_interval=10)).run()
        # Strict requirement: under 60 seconds across all 8 subsystems (expected ~22-35s)
        self.assertLess(res.elapsed_seconds, 45.0)
        self.assertGreater(len(res.events), 50)
        self.assertGreater(len(res.world.wars), 0)
        self.assertGreater(len(res.world.factions), 1)

    def test_archive_destruction_triggers_global_tech_lost_and_rediscovery(self) -> None:
        import random
        from simworld.knowledge import (
            burn_archive_and_check_loss,
            excavate_lost_tech_from_region,
            recompute_settlement_derived_stats,
        )

        engine = SimulationEngine(SimulationConfig(seed=99, years=1))
        world = engine.world
        world.year = 50
        s = world.settlements[1]
        s.has_archive = True
        s.archive_level = 2
        s.known_techs.add("gunpowder")
        recompute_settlement_derived_stats(s)
        prev_tech = s.tech_level

        emitted: list[tuple[str, int, str]] = []

        def capture(ev_type: str, impact: int, summary: str, _actors=None, _sid=None) -> None:
            emitted.append((ev_type, impact, summary))

        burn_archive_and_check_loss(
            world, s, cause="siege sack", rng=random.Random(1), emit=capture, severity=0.95
        )
        ev_types = [t for t, _, _ in emitted]
        self.assertIn("ARCHIVE_BURNED", ev_types)
        self.assertIn("TECH_LOST", ev_types)
        self.assertIn("gunpowder", world.lost_techs)
        self.assertLess(s.tech_level, prev_tech)

        # Rediscover via excavation of the buried ruins
        region = world.regions[s.region_id]
        ruler = world.characters[s.ruler_id]
        ruler.traits["curiosity"] = 0.98
        ruler.traits["cunning"] = 0.98
        recovered = False
        for try_seed in range(10):
            if excavate_lost_tech_from_region(world, s, ruler, region, random.Random(try_seed), capture):
                recovered = True
                break
        self.assertTrue(recovered)
        self.assertNotIn("gunpowder", world.lost_techs)
        self.assertIn("TECH_REDISCOVERED", [t for t, _, _ in emitted])

    def test_no_emergent_races_at_year_zero_and_lifespan_contrast(self) -> None:
        from simworld.races import RACE_CATALOG

        engine = SimulationEngine(SimulationConfig(seed=42, years=1500))
        # Year 0 invariant: all 5 base races present, strictly zero Half-Elf or Half-Orc
        year0_races = {s.race for s in engine.world.settlements.values()}
        self.assertEqual(year0_races, {"Human", "Elf", "Dwarf", "Dragonborn", "Halfling"})
        self.assertNotIn("Half-Elf", year0_races)
        self.assertNotIn("Half-Orc", year0_races)
        self.assertGreaterEqual(len(RACE_CATALOG), 18)

        res = engine.run()
        elf_ages = [c.age for c in res.world.characters.values() if c.race == "Elf" and not c.alive and c.death_cause == "old age"]
        human_ages = [c.age for c in res.world.characters.values() if c.race == "Human" and not c.alive and c.death_cause == "old age"]
        self.assertTrue(elf_ages and human_ages)
        self.assertGreater(max(elf_ages), max(human_ages) * 4)
        self.assertGreater(len(res.world.emerged_races), 0)

    def test_deterministic_60x60_biome_map_and_habitat_fitness(self) -> None:
        from simworld.models import Biome
        from simworld.world_map import generate_world_map

        wm1 = generate_world_map(seed=42, width=60, height=60)
        wm2 = generate_world_map(seed=42, width=60, height=60)
        self.assertEqual(wm1.to_compact_dict(), wm2.to_compact_dict())

        dist = wm1.biome_distribution()
        for req_biome in ("PLAINS", "FOREST", "VOLCANIC", "TUNDRA", "COASTAL", "UNDERGROUND", "OCEAN"):
            self.assertGreater(dist[req_biome], 0, f"Missing biome {req_biome}")

        forest_tile = next(t for t in wm1.tiles if t.biome == Biome.FOREST)
        volcanic_tile = next(t for t in wm1.tiles if t.biome == Biome.VOLCANIC)
        tundra_tile = next(t for t in wm1.tiles if t.biome == Biome.TUNDRA)
        under_tile = next(t for t in wm1.tiles if t.biome == Biome.UNDERGROUND)

        self.assertGreater(wm1.compute_habitat_fitness("wood_elf", forest_tile), wm1.compute_habitat_fitness("human", forest_tile))
        self.assertGreater(wm1.compute_habitat_fitness("dragonborn_red", volcanic_tile), wm1.compute_habitat_fitness("human", volcanic_tile))
        self.assertGreater(wm1.compute_habitat_fitness("dragonborn_white", tundra_tile), wm1.compute_habitat_fitness("human", tundra_tile))
        self.assertGreater(wm1.compute_habitat_fitness("dark_elf", under_tile), wm1.compute_habitat_fitness("human", under_tile))

    def test_9x9_diplomacy_matrix_offsets_grudge_decay_and_mediation(self) -> None:
        import random
        from simworld.diplomacy import (
            BASE_DIPLOMACY_MATRIX,
            apply_common_threat_boost,
            compute_initial_relation_score,
            get_or_create_relation,
            step_diplomacy_phase,
        )
        from simworld.models import DiplomacyStatus, Faction, FactionTier

        # 1. Verify exact 9x9 matrix values
        self.assertEqual(BASE_DIPLOMACY_MATRIX["Halfling"]["Halfling"], 40)
        self.assertEqual(BASE_DIPLOMACY_MATRIX["Dragonborn_Metallic"]["Dragonborn_Chromatic"], -60)
        self.assertEqual(BASE_DIPLOMACY_MATRIX["Dragonborn_Chromatic"]["Dragonborn_Chromatic"], -10)
        self.assertEqual(BASE_DIPLOMACY_MATRIX["Elf_HW"]["Dark_Elf"], -70)
        self.assertEqual(BASE_DIPLOMACY_MATRIX["Half_Elf"]["Human"], 30)

        # 2. Verify Sub-race Offsets & Grudge Decay + Half-Elf Mediation
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        # Create test factions: High Elf, Human, Dwarf, Half-Elf
        f_he = Faction(101, "High Elf", "H1", 1, None, "Archivist", 1, "Elf", "high_elf", FactionTier.CITY_STATE, alive=True)
        f_hu = Faction(102, "Human", "H2", 1, None, "Expansionist", 1, "Human", "human", FactionTier.CITY_STATE, alive=True)
        f_dw = Faction(103, "Mountain Dwarf", "H3", 1, None, "Traditionalist", 1, "Dwarf", "mountain_dwarf", FactionTier.CITY_STATE, alive=True)
        f_helf = Faction(104, "Half-Elf", "H4", 1, None, "Mercantile", 1, "Half-Elf", "half_elf", FactionTier.CITY_STATE, alive=True)
        for fac in (f_he, f_hu, f_dw, f_helf):
            w.factions[fac.id] = fac

        # High Elf vs Human: base +10, offset -15 => -5
        self.assertEqual(compute_initial_relation_score(w, f_he, f_hu), -5.0)
        # Mountain Dwarf vs Human: base +10, offset -15 => -5
        self.assertEqual(compute_initial_relation_score(w, f_dw, f_hu), -5.0)

        # Common Threat +20 boost
        events_out: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: events_out.append((et, imp, sm))
        rel_dw_he = get_or_create_relation(w, f_dw.id, f_he.id)
        before = rel_dw_he.score
        apply_common_threat_boost(w, {f_dw.id, f_he.id}, "Dragon Migration", emit)
        self.assertEqual(rel_dw_he.score, before + 20.0)

        # Half-Elf Mediation accelerates grudge decay and heals hostile pair
        rel_hu_dw = get_or_create_relation(w, f_hu.id, f_dw.id)
        rel_hu_dw.score = -45.0
        rel_hu_dw.grudge = 20.0
        get_or_create_relation(w, f_helf.id, f_hu.id).status = DiplomacyStatus.ALLIED
        get_or_create_relation(w, f_helf.id, f_dw.id).status = DiplomacyStatus.ALLIED

        step_diplomacy_phase(w, random.Random(1), emit)
        self.assertGreater(rel_hu_dw.score, -45.0)
        self.assertLess(rel_hu_dw.grudge, 20.0)

    def test_fiends_blood_war_infernal_pact_and_tiefling_emergence(self) -> None:
        import random
        from simworld.diplomacy import get_or_create_relation
        from simworld.fiends import (
            _corrupt_tile,
            _open_abyssal_rift,
            _step_tiefling_emergence,
            enforce_fiendish_diplomacy_locks,
            ensure_fiendish_factions,
        )
        from simworld.models import Biome, DiplomacyStatus

        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        devil, demon = ensure_fiendish_factions(w)
        enforce_fiendish_diplomacy_locks(w)

        # Blood War hardcoded -100 AT_WAR
        bw = get_or_create_relation(w, devil.id, demon.id)
        self.assertEqual(bw.score, -100.0)
        self.assertEqual(bw.status, DiplomacyStatus.AT_WAR)

        # Demon relation locked at -100 to mortals
        r_dem_hu = get_or_create_relation(w, demon.id, 1)
        self.assertEqual(r_dem_hu.score, -100.0)
        self.assertEqual(r_dem_hu.status, DiplomacyStatus.AT_WAR)

        # Abyssal Rift opens & corrupts tiles into CORRUPTED_WASTELAND
        ev_list: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: ev_list.append((et, imp, sm))
        w.year = 80
        rift = _open_abyssal_rift(w, random.Random(5), emit, "test tear")
        self.assertIsNotNone(rift)
        assert rift is not None
        self.assertEqual(w.world_map.tile_at(rift.x, rift.y).biome, Biome.CORRUPTED_WASTELAND)
        self.assertIn("ABYSSAL_RIFT_OPENED", [t for t, _, _ in ev_list])

        # Tiefling emergence after 100 years under Infernal Pact
        s = w.settlements[1]
        s.has_infernal_pact = True
        s.pact_years = 100
        s.minority_race = None
        for try_seed in range(15):
            _step_tiefling_emergence(
                w,
                random.Random(try_seed),
                emit,
                spawn_char_fn=eng._spawn_and_register_char,
                create_faction_fn=lambda ww, st, ch, rr: w.factions[1],
                max_active_settlements=20,
            )
            if "tiefling" in w.emerged_races:
                break
        self.assertIn("tiefling", w.emerged_races)

    def test_12x12_fiendish_matrix_vassal_blood_war_and_tiefling_stigma_decay(self) -> None:
        import random
        from simworld.diplomacy import (
            BASE_DIPLOMACY_MATRIX,
            compute_initial_relation_score,
            get_or_create_relation,
        )
        from simworld.fiends import (
            _open_abyssal_rift,
            clear_tiefling_stigma,
            compute_infernal_pact_acceptance_prob,
            enforce_fiendish_diplomacy_locks,
            ensure_fiendish_factions,
            grant_blood_war_devil_bonus,
            sign_infernal_pact,
        )
        from simworld.models import DiplomacyStatus, Faction, FactionTier

        # 1. Verify 13x13 symmetry and key Tiefling / Aasimar / Devil / Demon cells
        expected_groups = {
            "Human", "Elf_HW", "Dark_Elf", "Dwarf",
            "Dragonborn_Metallic", "Dragonborn_Chromatic",
            "Halfling", "Half_Elf", "Half_Orc",
            "Tiefling", "Aasimar", "Devil", "Demon",
        }
        self.assertEqual(set(BASE_DIPLOMACY_MATRIX.keys()), expected_groups)
        for g1 in expected_groups:
            for g2 in expected_groups:
                self.assertEqual(
                    BASE_DIPLOMACY_MATRIX[g1][g2],
                    BASE_DIPLOMACY_MATRIX[g2][g1],
                    f"Asymmetric matrix cell ({g1}, {g2})",
                )
        self.assertEqual(BASE_DIPLOMACY_MATRIX["Demon"]["Demon"], -50)
        for g in expected_groups - {"Demon"}:
            self.assertEqual(BASE_DIPLOMACY_MATRIX["Demon"][g], -100)
        self.assertEqual(BASE_DIPLOMACY_MATRIX["Devil"]["Dark_Elf"], -20)
        self.assertEqual(BASE_DIPLOMACY_MATRIX["Devil"]["Dragonborn_Chromatic"], -15)
        self.assertEqual(BASE_DIPLOMACY_MATRIX["Devil"]["Dragonborn_Metallic"], -80)
        self.assertEqual(BASE_DIPLOMACY_MATRIX["Devil"]["Devil"], 20)
        self.assertEqual(BASE_DIPLOMACY_MATRIX["Tiefling"]["Half_Orc"], 15)
        self.assertEqual(BASE_DIPLOMACY_MATRIX["Tiefling"]["Half_Elf"], 10)
        self.assertEqual(BASE_DIPLOMACY_MATRIX["Tiefling"]["Tiefling"], 30)
        self.assertEqual(BASE_DIPLOMACY_MATRIX["Tiefling"]["Devil"], -10)
        self.assertEqual(BASE_DIPLOMACY_MATRIX["Tiefling"]["Elf_HW"], -25)

        # 2. Verify Devil pact susceptibility ordering & Infernal Pact VASSAL + -60 fallout
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        devil, _demon = ensure_fiendish_factions(w)
        f_delf = Faction(201, "Drow", "D1", 1, None, "Expansionist", 1, "Elf", "dark_elf", FactionTier.CITY_STATE, alive=True)
        f_dbc = Faction(202, "Red Clan", "D2", 1, None, "Expansionist", 1, "Dragonborn", "dragonborn_red", FactionTier.CITY_STATE, alive=True)
        f_dbm = Faction(203, "Gold Clan", "D3", 1, None, "Archivist", 1, "Dragonborn", "dragonborn_gold", FactionTier.CITY_STATE, alive=True)
        f_elf = Faction(204, "Wood Realm", "D4", 1, None, "Traditionalist", 1, "Elf", "wood_elf", FactionTier.CITY_STATE, alive=True)
        f_dwf = Faction(205, "Hill Hold", "D5", 1, None, "Traditionalist", 1, "Dwarf", "hill_dwarf", FactionTier.CITY_STATE, alive=True)
        f_hlf = Faction(206, "Shire", "D6", 1, None, "Mercantile", 1, "Halfling", "stout_halfling", FactionTier.CITY_STATE, alive=True)
        f_tief = Faction(207, "Ashen Pactless", "D7", 1, None, "Mercantile", 1, "Tiefling", "tiefling", FactionTier.CITY_STATE, alive=True)
        f_hu = Faction(208, "Human Keep", "D8", 1, None, "Expansionist", 1, "Human", "human", FactionTier.CITY_STATE, alive=True)
        for fac in (f_delf, f_dbc, f_dbm, f_elf, f_dwf, f_hlf, f_tief, f_hu):
            w.factions[fac.id] = fac

        enforce_fiendish_diplomacy_locks(w)
        self.assertEqual(get_or_create_relation(w, devil.id, f_delf.id).score, -20.0)
        self.assertEqual(get_or_create_relation(w, devil.id, f_dbc.id).score, -15.0)
        self.assertEqual(get_or_create_relation(w, devil.id, f_dbm.id).score, -80.0)

        p_dbc = compute_infernal_pact_acceptance_prob(w, f_dbc, is_desperate=True)
        p_delf = compute_infernal_pact_acceptance_prob(w, f_delf, is_desperate=True)
        p_hu = compute_infernal_pact_acceptance_prob(w, f_hu, is_desperate=True)
        p_dbm = compute_infernal_pact_acceptance_prob(w, f_dbm, is_desperate=True)
        self.assertGreater(p_dbc, p_delf)
        self.assertGreater(p_delf, p_hu)
        self.assertGreater(p_hu, p_dbm)

        # Record pre-pact standings with good races before signing
        pre_elf = get_or_create_relation(w, f_delf.id, f_elf.id).score
        pre_dwf = get_or_create_relation(w, f_delf.id, f_dwf.id).score
        pre_hlf = get_or_create_relation(w, f_delf.id, f_hlf.id).score
        pre_dbm = get_or_create_relation(w, f_delf.id, f_dbm.id).score

        ev_list: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: ev_list.append((et, imp, sm))
        sign_infernal_pact(w, f_delf, None, "desperation in war", emit)

        r_dev_delf = get_or_create_relation(w, devil.id, f_delf.id)
        self.assertEqual(r_dev_delf.score, 50.0)
        self.assertEqual(r_dev_delf.status, DiplomacyStatus.VASSAL)
        self.assertEqual(get_or_create_relation(w, f_delf.id, f_elf.id).score, max(-100.0, pre_elf - 60.0))
        self.assertEqual(get_or_create_relation(w, f_delf.id, f_dwf.id).score, max(-100.0, pre_dwf - 60.0))
        self.assertEqual(get_or_create_relation(w, f_delf.id, f_hlf.id).score, max(-100.0, pre_hlf - 60.0))
        self.assertEqual(get_or_create_relation(w, f_delf.id, f_dbm.id).score, max(-100.0, pre_dbm - 60.0))

        # 3. Verify Blood War temporary +40 Devil bonus while fighting an active Rift
        w.year = 100
        rift = _open_abyssal_rift(w, random.Random(3), emit, "test rift")
        assert rift is not None
        r_dev_hu = get_or_create_relation(w, devil.id, f_hu.id)
        self.assertEqual(r_dev_hu.score, -45.0)
        grant_blood_war_devil_bonus(w, f_hu.id, emit, duration=5)
        self.assertEqual(r_dev_hu.score, -5.0)
        self.assertEqual(r_dev_hu.status, DiplomacyStatus.TRUCE)
        # Once Rift closes and truce expires, temporary +40 bonus cleanly drops back to -45
        rift.active = False
        w.year = 200
        enforce_fiendish_diplomacy_locks(w)
        self.assertEqual(r_dev_hu.score, -45.0)
        self.assertEqual(r_dev_hu.status, DiplomacyStatus.NEUTRAL)

        # 4. Verify Per-Faction Tiefling Stigma Decay (+25 permanent to all mortal races)
        pre_tief_hu = get_or_create_relation(w, f_tief.id, f_hu.id).score
        pre_tief_elf = get_or_create_relation(w, f_tief.id, f_elf.id).score
        self.assertEqual(pre_tief_hu, -20.0)
        self.assertEqual(pre_tief_elf, -25.0)
        cleared = clear_tiefling_stigma(w, f_tief, "defeating an Abyssal Rift", emit)
        self.assertTrue(cleared)
        self.assertTrue(f_tief.stigma_cleared)
        self.assertEqual(get_or_create_relation(w, f_tief.id, f_hu.id).score, 5.0)
        self.assertEqual(get_or_create_relation(w, f_tief.id, f_elf.id).score, 0.0)
        self.assertEqual(compute_initial_relation_score(w, f_tief, f_hu), 5.0)
        self.assertIn("TIEFLING_STIGMA_CLEARED", [t for t, _, _ in ev_list])

    def test_biome_ecology_flora_domestication_blight_and_extinction(self) -> None:
        import random
        from simworld.ecology import (
            ECOLOGY_CONFIG,
            deplete_zone_flora_from_disaster,
            get_eco_zone,
            get_faction_domestication_military_bonus,
            get_firelichen_research_bonus,
            get_fleshwart_growth_multiplier,
            get_settlement_eco_defense_bonus,
            has_bluecap_winter_immunity,
            sync_settlement_eco_defense,
            trigger_fleshwart_bloom,
            update_ecology,
        )
        from simworld.fiends import _corrupt_tile
        from simworld.knowledge import recompute_settlement_derived_stats
        from simworld.models import Biome

        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        # 1. Verify Spatial Eco-Zones across all 6 natural biomes
        self.assertGreaterEqual(len(w.eco_zones), 18)
        self.assertEqual(
            set(ECOLOGY_CONFIG.keys()),
            {"FOREST", "UNDERGROUND", "TUNDRA", "VOLCANIC", "COASTAL", "PLAINS", "CORRUPTED_WASTELAND"},
        )

        # 2. Verify Duskwood defense bonus & loss on fire/war depletion
        forest_s = next((s for s in w.settlements.values() if s.biome == Biome.FOREST), None)
        self.assertIsNotNone(forest_s)
        assert forest_s is not None
        self.assertGreaterEqual(get_settlement_eco_defense_bonus(w, forest_s), 1.4)
        fz = get_eco_zone(w, forest_s.x, forest_s.y, Biome.FOREST)
        assert fz is not None
        deplete_zone_flora_from_disaster(w, forest_s, amount=100.0)
        self.assertEqual(fz.resource_abundance, 0.0)
        self.assertEqual(get_settlement_eco_defense_bonus(w, forest_s), 0.0)

        # 3. Verify Bluecap immunity, Firelichen research bonus, & 10-year Fleshwart bloom
        under_s = next((s for s in w.settlements.values() if s.biome == Biome.UNDERGROUND), None)
        if under_s is not None:
            self.assertTrue(has_bluecap_winter_immunity(w, under_s))

        volc_s = next((s for s in w.settlements.values() if s.biome == Biome.VOLCANIC), None)
        if volc_s is not None:
            self.assertGreater(get_firelichen_research_bonus(w, volc_s, "gunpowder"), 0.0)

        plains_s = next((s for s in w.settlements.values() if s.biome == Biome.PLAINS), None)
        if plains_s is not None:
            w.year = 50
            self.assertEqual(get_fleshwart_growth_multiplier(w, plains_s), 1.0)
            self.assertTrue(trigger_fleshwart_bloom(w, plains_s))
            self.assertEqual(get_fleshwart_growth_multiplier(w, plains_s), 1.35)

        # 4. Verify 7th trait animal_affinity + FAUNA_DOMESTICATED on Faction
        s1 = w.settlements[1]
        ruler1 = w.characters[s1.ruler_id]
        self.assertIn("animal_affinity", ruler1.traits)
        ruler1.traits["animal_affinity"] = 0.96
        s1.tech_level = 5.0
        fac1 = w.factions[s1.faction_id]
        ev_out: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: ev_out.append((et, imp, sm))
        w.year = 55
        for try_seed in range(60):
            update_ecology(w, random.Random(try_seed), emit, eng._destroy_settlement, recompute_settlement_derived_stats)
            if fac1.domesticated_fauna:
                break
        self.assertTrue(fac1.domesticated_fauna)
        self.assertIn("FAUNA_DOMESTICATED", [t for t, _, _ in ev_out])

        # 5. Verify CORPSE_BOMB_OUTBREAK near CORRUPTED_WASTELAND tile
        _corrupt_tile(w, int(round(s1.x)), int(round(s1.y)), heal_year=300)
        s1.population = 400
        s1.last_spore_outbreak_year = -100
        w.year = 61
        for try_seed in range(80):
            update_ecology(w, random.Random(try_seed), emit, eng._destroy_settlement, recompute_settlement_derived_stats)
            if any(t == "CORPSE_BOMB_OUTBREAK" for t, _, _ in ev_out):
                break
        self.assertIn("CORPSE_BOMB_OUTBREAK", [t for t, _, _ in ev_out])

        # 6. Verify map-wide SPECIES_EXTINCT + Unified Dragon Ecology silencing migrations
        for z in w.eco_zones.values():
            if "True Dragons" in z.apex_populations:
                z.apex_populations["True Dragons"] = 0.0
        w.year = 65
        update_ecology(w, random.Random(1), emit, eng._destroy_settlement, recompute_settlement_derived_stats)
        self.assertIn("True Dragons", w.extinct_species)
        self.assertIn("SPECIES_EXTINCT", [t for t, _, _ in ev_out])
        self.assertEqual(w.dragon_population, 0)
        w.year = 120
        self.assertFalse(eng._phase_global_threats())

    def test_celestials_aos_decree_chosen_host_purification_zealotry_and_aasimar(self) -> None:
        import random
        from simworld.celestials import (
            _step_aasimar_emergence,
            _step_celestial_hosts,
            _step_zealotry_holy_wars,
            _try_anoint_chosen,
            _try_spawn_celestial_host,
            compute_fiend_threat,
            purify_tiles_around,
        )
        from simworld.diplomacy import (
            BASE_DIPLOMACY_MATRIX,
            compute_initial_relation_score,
            create_faction_for_settlement,
        )
        from simworld.fiends import _corrupt_tile, _open_abyssal_rift, clear_tiefling_stigma, ensure_fiendish_factions, sign_infernal_pact
        from simworld.models import Biome, Faction, FactionTier
        from simworld.races import compute_annual_mortality
        from simworld.warfare import declare_war

        # 1. Verify Aasimar absent at Year 0 and 13x13 diplomacy matrix values
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        self.assertNotIn("Aasimar", {s.race for s in w.settlements.values()})
        self.assertEqual(BASE_DIPLOMACY_MATRIX["Aasimar"]["Elf_HW"], 25)
        self.assertEqual(BASE_DIPLOMACY_MATRIX["Aasimar"]["Dragonborn_Metallic"], 25)
        self.assertEqual(BASE_DIPLOMACY_MATRIX["Aasimar"]["Halfling"], 25)
        self.assertEqual(BASE_DIPLOMACY_MATRIX["Aasimar"]["Devil"], -70)
        self.assertEqual(BASE_DIPLOMACY_MATRIX["Aasimar"]["Demon"], -100)
        self.assertEqual(BASE_DIPLOMACY_MATRIX["Aasimar"]["Tiefling"], -25)

        f_aas = Faction(301, "Radiant Hold", "R1", 1, None, "Archivist", 1, "Aasimar", "aasimar", FactionTier.CITY_STATE, alive=True)
        f_tief = Faction(302, "Brimstone Free", "R2", 1, None, "Mercantile", 1, "Tiefling", "tiefling", FactionTier.CITY_STATE, alive=True)
        w.factions[301] = f_aas
        w.factions[302] = f_tief
        self.assertEqual(compute_initial_relation_score(w, f_aas, f_tief), -25.0)
        ev_out: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: ev_out.append((et, imp, sm))
        clear_tiefling_stigma(w, f_tief, "defeating Demons", emit)
        self.assertEqual(compute_initial_relation_score(w, f_aas, f_tief), 0.0)

        # 2. Ao's Decree: zero intervention when fiend_threat < 25
        self.assertLess(compute_fiend_threat(w), 25.0)
        s1 = w.settlements[1]
        r1 = w.characters[s1.ruler_id]
        r1.traits["courage"] = 0.92
        r1.traits["empathy"] = 0.92
        s1.faith_level = 85.0
        self.assertIsNone(_try_anoint_chosen(w, random.Random(1), emit))
        self.assertIsNone(_try_spawn_celestial_host(w, random.Random(1), emit))

        # 3. Raise fiend_threat >= 25 -> Tier 1 Chosen anointed (+50y lifespan)
        ensure_fiendish_factions(w)
        w.year = 100
        rift1 = _open_abyssal_rift(w, random.Random(2), emit, "crisis 1")
        assert rift1 is not None
        self.assertGreaterEqual(compute_fiend_threat(w), 25.0)
        chosen = None
        for try_seed in range(30):
            chosen = _try_anoint_chosen(w, random.Random(try_seed), emit)
            if chosen is not None:
                break
        self.assertIsNotNone(chosen)
        assert chosen is not None
        self.assertTrue(chosen.is_chosen)
        self.assertIn("DIVINE_CHOSEN_ANOINTED", [t for t, _, _ in ev_out])
        self.assertLess(
            compute_annual_mortality(85, "human", 2.0, extra_lifespan=50),
            compute_annual_mortality(85, "human", 2.0, extra_lifespan=0),
        )

        # 4. Raise fiend_threat >= 60 -> Tier 2 Celestial Host descends, purifies land, liberates vassal, sets 200y cooldown
        rift2 = _open_abyssal_rift(w, random.Random(3), emit, "crisis 2")
        assert rift2 is not None
        fac2 = next(f for f in w.living_factions() if f.id != s1.faction_id and f.id < 300)
        sign_infernal_pact(w, fac2, None, "desperation", emit)
        self.assertGreaterEqual(compute_fiend_threat(w), 60.0)
        host = _try_spawn_celestial_host(w, random.Random(4), emit)
        self.assertIsNotNone(host)
        assert host is not None
        self.assertIn("CELESTIAL_HOST_DESCENDED", [t for t, _, _ in ev_out])

        # Advance host campaign until ascent & verify purification + 200-year cooldown
        for step in range(20):
            w.year = 101 + step
            _step_celestial_hosts(w, random.Random(step + 10), emit)
            if not host.active:
                break
        self.assertFalse(host.active)
        self.assertGreaterEqual(w.celestial_cooldown_until, w.year + 190)
        self.assertIn("LAND_PURIFIED", [t for t, _, _ in ev_out])

        # 5. Direct purification restores original biome cleanly
        orig_biome = w.world_map.tile_at(s1.x, s1.y).biome
        _corrupt_tile(w, int(round(s1.x)), int(round(s1.y)), heal_year=500)
        self.assertEqual(w.world_map.tile_at(s1.x, s1.y).biome, Biome.CORRUPTED_WASTELAND)
        purified = purify_tiles_around(w, s1.x, s1.y, radius=3.0, emit=emit, purifier_label="test solar")
        self.assertGreaterEqual(purified, 1)
        self.assertEqual(w.world_map.tile_at(s1.x, s1.y).biome, orig_biome)

        # 6. Mortal Zealotry triggers HOLY_WAR_DECLARED against tainted neighbor
        s1.zealotry = 95.0
        fac2.freed_from_pact = True
        for try_seed in range(40):
            _step_zealotry_holy_wars(w, random.Random(try_seed), emit, declare_war)
            if any(t == "HOLY_WAR_DECLARED" for t, _, _ in ev_out):
                break
        self.assertIn("HOLY_WAR_DECLARED", [t for t, _, _ in ev_out])

        # 7. Emergent Race Aasimar awakens in settlement saved by Celestial Host
        s1.celestial_saved_year = w.year
        s1.minority_race = None
        for try_seed in range(20):
            _step_aasimar_emergence(
                w,
                random.Random(try_seed),
                emit,
                spawn_char_fn=eng._spawn_and_register_char,
                create_faction_fn=create_faction_for_settlement,
                max_active_settlements=20,
            )
            if "aasimar" in w.emerged_races:
                break
        self.assertIn("aasimar", w.emerged_races)

    def test_weave_fluctuation_forbidden_ritual_spellplague_and_dead_magic_zone(self) -> None:
        import random
        from simworld.knowledge import TECH_CATALOG, research_settlement_knowledge
        from simworld.weave import (
            attempt_forbidden_ritual,
            compute_magic_dependency,
            get_weave_settlement_modifiers,
            is_in_dead_magic_zone,
            is_spellplague_active,
            trigger_spellplague,
            update_weave_year,
        )

        # 1. Verify apex arcane techs & stark contrast between high-magic vs mundane cities
        self.assertIn("mythallar_core", TECH_CATALOG)
        self.assertIn("netherese_arcana", TECH_CATALOG)

        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 300
        s_arcane = w.settlements[1]
        s_mundane = w.settlements[2]
        s_arcane.known_techs.update({"alchemical_fire", "wyrm_lore", "runic_metallurgy", "mythallar_core", "netherese_arcana"})
        s_arcane.relics = 8
        s_arcane.archive_level = 2
        s_mundane.known_techs = {"crop_rotation", "ironworking", "gunpowder", "stone_vaults"}
        s_mundane.relics = 0
        s_mundane.archive_level = 0
        s_mundane.subrace_id = "mountain_dwarf"

        dep_arc = compute_magic_dependency(s_arcane)
        dep_mun = compute_magic_dependency(s_mundane)
        self.assertGreaterEqual(dep_arc, 0.80)
        self.assertLessEqual(dep_mun, 0.05)

        # Stable Weave boosts arcane city
        f_arc_ok, cap_arc_ok, def_arc_ok = get_weave_settlement_modifiers(w, s_arcane)
        self.assertGreater(f_arc_ok, 0.10)
        self.assertGreater(cap_arc_ok, 1.20)
        self.assertGreater(def_arc_ok, 1.0)

        # 2. Trigger Spellplague (Karsus's Folly) -> arcane city crashes, mundane city insulated, DMZ formed
        ev_out: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: ev_out.append((et, imp, sm))
        caster = w.characters[s_arcane.ruler_id]
        s_arcane.population = 800
        dmz = trigger_spellplague(
            w, s_arcane, caster, "Karsus's Ascension Ritual", random.Random(7), emit, eng._kill_character, eng._destroy_settlement
        )
        self.assertTrue(is_spellplague_active(w))
        self.assertEqual(w.weave_stability, 5.0)
        self.assertTrue(is_in_dead_magic_zone(w, s_arcane.x, s_arcane.y))
        self.assertFalse(caster.alive)
        self.assertIn("SPELLPLAGUE_TRIGGERED", [t for t, _, _ in ev_out])
        self.assertIn("DEAD_MAGIC_ZONE_FORMED", [t for t, _, _ in ev_out])
        self.assertIn("netherese_arcana", w.lost_techs)
        self.assertIn("mythallar_core", w.lost_techs)

        # Arcane blackout hits magic-dependent city hard while mundane fortress is untouched
        s_arcane.magic_dependency = 0.85
        f_arc_bad, cap_arc_bad, def_arc_bad = get_weave_settlement_modifiers(w, s_arcane)
        f_mun_bad, cap_mun_bad, def_mun_bad = get_weave_settlement_modifiers(w, s_mundane)
        self.assertLess(f_arc_bad, -0.35)
        self.assertLess(cap_arc_bad, 0.65)
        self.assertLess(def_arc_bad, -1.5)
        self.assertEqual((f_mun_bad, cap_mun_bad, def_mun_bad), (0.0, 1.0, 0.0))

        # Dead Magic Zone heals after expiration
        w.year = dmz.expires_year
        update_weave_year(w, random.Random(1), emit, eng._kill_character, eng._destroy_settlement)
        self.assertFalse(dmz.active)
        self.assertIn("DEAD_MAGIC_ZONE_HEALED", [t for t, _, _ in ev_out])

        # 3. High-risk / High-reward Forbidden Ritual success drains -25 Weave Stability & grants Arcane Golden Age
        w.spellplague_until = 0
        w.weave_stability = 100.0
        s_test = w.settlements[2]
        r_test = w.characters[s_test.ruler_id]
        r_test.alive = True
        succeeded = False
        for try_seed in range(30):
            w.weave_stability = 100.0
            w.spellplague_until = 0
            outcome = attempt_forbidden_ritual(
                w, s_test, r_test, random.Random(try_seed), emit, eng._kill_character, eng._destroy_settlement
            )
            if outcome == "SUCCEEDED":
                succeeded = True
                break
        self.assertTrue(succeeded)
        self.assertEqual(w.weave_stability, 75.0)
        self.assertGreater(s_test.arcane_golden_age_until, w.year)
        self.assertIn("FORBIDDEN_RITUAL_SUCCEEDED", [t for t, _, _ in ev_out])

    def test_lichdom_ascension_necropolis_phylactery_and_hero_slaying(self) -> None:
        import random
        from simworld.celestials import compute_fiend_threat
        from simworld.diplomacy import get_or_create_relation
        from simworld.lichdom import (
            destroy_lich_permanently,
            handle_lich_battle_slaying,
            try_lichdom_ritual,
            update_lichdom_year,
        )
        from simworld.warfare import declare_war

        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 200
        s1 = w.settlements[1]
        r1 = w.characters[s1.ruler_id]
        r1.age = 62
        r1.traits["ambition"] = 0.94
        r1.traits["cunning"] = 0.92
        r1.traits["empathy"] = 0.15
        s1.tech_level = 5.5

        ev_out: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: ev_out.append((et, imp, sm))

        # 1. Blocked during Spellplague, succeeds once Weave holds
        w.spellplague_until = 220
        self.assertFalse(try_lichdom_ritual(w, s1, r1, random.Random(1), emit, eng._kill_character))
        w.spellplague_until = 0

        ascended = False
        for try_seed in range(60):
            r1.alive = True
            r1.is_lich = False
            if try_lichdom_ritual(w, s1, r1, random.Random(try_seed), emit, eng._kill_character):
                ascended = True
                break
        self.assertTrue(ascended)
        self.assertTrue(r1.is_lich)
        self.assertEqual(r1.phylactery_settlement_id, s1.id)
        self.assertIn("LICH_ASCENDED", [t for t, _, _ in ev_out])

        # 2. Eternal undeath: Lich does not die of old age across 100+ years & city becomes a Necropolis
        pre_rel = get_or_create_relation(w, s1.faction_id, 2).score
        for yr in range(201, 310):
            w.year = yr
            r1.age += 1
            update_lichdom_year(w, random.Random(yr), emit, eng._kill_character, declare_war)
        self.assertTrue(r1.alive)
        self.assertTrue(s1.is_necropolis)
        self.assertGreaterEqual(s1.undead_ratio, 0.50)
        self.assertIn("NECROPOLIS_RISEN", [t for t, _, _ in ev_out])
        self.assertLess(get_or_create_relation(w, s1.faction_id, 2).score, pre_rel)
        self.assertGreaterEqual(compute_fiend_threat(w), 12.0)

        # 3. Phylactery regeneration survives open-field battle death
        reformed = handle_lich_battle_slaying(w, r1, "rival knights", random.Random(2), emit, eng._kill_character)
        self.assertTrue(reformed)
        self.assertTrue(r1.alive)
        self.assertEqual(r1.reformed_count, 1)
        self.assertIn("LICH_REFORMED", [t for t, _, _ in ev_out])

        # 4. Permanent destruction shatters Phylactery & lowers undead_ratio
        pre_undead = s1.undead_ratio
        destroy_lich_permanently(w, r1, "Mortal Chosen Hero", "Phylactery shattered", emit, eng._kill_character)
        self.assertFalse(r1.alive)
        self.assertIsNone(r1.phylactery_settlement_id)
        self.assertEqual(w.liches_destroyed, 1)
        self.assertLess(s1.undead_ratio, pre_undead)
        self.assertIn("LICH_DESTROYED", [t for t, _, _ in ev_out])

    def test_landless_shadow_orders_cells_ops_and_purges(self) -> None:
        import random
        from simworld.knowledge import recompute_settlement_derived_stats
        from simworld.models import War
        from simworld.shadow_orders import (
            _step_black_network_op,
            _step_cult_of_the_wyrm_op,
            _step_emerald_enclave_op,
            get_settlement_shadow_cells,
            get_zhentarim_mercenary_bonus,
            harper_rescue_archive_tech,
            update_shadow_orders,
        )

        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 100
        self.assertEqual(
            set(w.shadow_orders.keys()),
            {"silver_harpers", "black_network", "emerald_enclave", "cult_of_the_wyrm"},
        )
        for order in w.shadow_orders.values():
            self.assertGreaterEqual(len(order.cell_settlement_ids), 1)

        ev_out: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: ev_out.append((et, imp, sm))

        # 1. Silver Harpers rescue endangered manuscript from burning archive
        harpers = w.shadow_orders["silver_harpers"]
        harpers.cell_settlement_ids = {1, 2}
        w.settlements[2].known_techs.discard("gunpowder")
        rescued: list[str] = []
        for try_seed in range(30):
            rescued = harper_rescue_archive_tech(
                w, w.settlements[1], ["gunpowder"], random.Random(try_seed), emit, recompute_settlement_derived_stats
            )
            if rescued:
                break
        self.assertEqual(rescued, ["gunpowder"])
        self.assertIn("gunpowder", w.settlements[2].known_techs)
        self.assertIn("HARPER_RESCUE", [t for t, _, _ in ev_out])
        self.assertIn("Silver Harpers", get_settlement_shadow_cells(w, 1))

        # 2. Black Network (Zhentarim) contracts shadow mercenaries during active war
        zhent = w.shadow_orders["black_network"]
        w.wars[1] = War(1, 1, 2, 95, "territorial_conquest", active=True)
        contracted = False
        for try_seed in range(20):
            if _step_black_network_op(w, zhent, random.Random(try_seed), emit, recompute_settlement_derived_stats):
                if any(t == "ZHENTARIM_MERCENARIES" for t, _, _ in ev_out):
                    contracted = True
                    break
        self.assertTrue(contracted)
        self.assertTrue(get_zhentarim_mercenary_bonus(w, 1) > 0.0 or get_zhentarim_mercenary_bonus(w, 2) > 0.0)

        # 3. Emerald Enclave rescues endangered apex species from brink of extinction
        enclave = w.shadow_orders["emerald_enclave"]
        any_zone = next(iter(w.eco_zones.values()))
        any_sp = next(iter(any_zone.apex_populations.keys()))
        any_zone.apex_populations[any_sp] = 8.0
        self.assertTrue(_step_emerald_enclave_op(w, enclave, random.Random(1), emit))
        self.assertGreater(any_zone.apex_populations[any_sp], 25.0)
        self.assertIn("ENCLAVE_INTERVENTION", [t for t, _, _ in ev_out])

        # 4. Cult of the Wyrm whispers forbidden lore to ambitious ruler & drains Weave Stability
        cult = w.shadow_orders["cult_of_the_wyrm"]
        cult.cell_settlement_ids = {1}
        r1 = w.characters[w.settlements[1].ruler_id]
        r1.traits["ambition"] = 0.80
        pre_weave = w.weave_stability
        self.assertTrue(_step_cult_of_the_wyrm_op(w, cult, random.Random(1), emit, recompute_settlement_derived_stats))
        self.assertLess(w.weave_stability, pre_weave)
        self.assertIn("CULT_WHISPER", [t for t, _, _ in ev_out])

        # 5. High-cunning ruler purges Shadow Cell, and resilient orders rebuild cells
        r1.traits["cunning"] = 0.98
        purged = False
        for try_seed in range(120):
            cult.cell_settlement_ids.add(1)
            w.year = 105
            update_shadow_orders(w, random.Random(try_seed), emit, recompute_settlement_derived_stats)
            if any(t == "SHADOW_CELL_PURGED" for t, _, _ in ev_out):
                purged = True
                break
        self.assertTrue(purged)

    def test_12_dnd_classes_and_cross_race_adventuring_parties(self) -> None:
        import random
        from simworld.adventurers import (
            MAX_ACTIVE_PARTIES,
            _pick_quest_for_party,
            _resolve_party_quest,
            _try_form_party,
            serialize_active_parties,
            update_adventuring_parties,
        )
        from simworld.dnd_classes import DND_CLASS_CATALOG
        from simworld.fiends import _open_abyssal_rift

        expected_classes = {
            "Fighter", "Wizard", "Cleric", "Rogue", "Ranger", "Paladin",
            "Bard", "Druid", "Warlock", "Barbarian", "Sorcerer", "Monk",
        }
        self.assertEqual(set(DND_CLASS_CATALOG.keys()), expected_classes)

        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 40
        # Every spawned ruler has one of the 12 D&D classes
        for c in w.characters.values():
            self.assertIn(c.dnd_class, expected_classes)

        ev_out: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: ev_out.append((et, imp, sm))

        # Spawn multiple concurrent cross-race parties (3-5 members each)
        parties = []
        for idx in range(3):
            p = _try_form_party(w, random.Random(10 + idx), emit)
            self.assertIsNotNone(p)
            assert p is not None
            parties.append(p)
            members = [w.characters[cid] for cid in p.member_ids]
            self.assertGreaterEqual(len(members), 3)
            self.assertLessEqual(len(members), 5)
            self.assertGreaterEqual(len({m.race for m in members}), 2)
            for m in members:
                self.assertIn(m.dnd_class, expected_classes)

        self.assertEqual(len(serialize_active_parties(w)), 3)
        self.assertIn("PARTY_FORMED", [t for t, _, _ in ev_out])

        # Verify Tier 3-4 party targets World-Threat quests (e.g. Abyssal Rift) & completes quests
        rift = _open_abyssal_rift(w, random.Random(5), emit, "test tear")
        assert rift is not None
        elite_party = parties[0]
        elite_members = [w.characters[cid] for cid in elite_party.member_ids]
        for m in elite_members:
            m.level = 15
        world_quest_picked = False
        for try_seed in range(25):
            _pick_quest_for_party(w, elite_party, elite_members, random.Random(try_seed), emit)
            if elite_party.quest_type in (
                "SEAL_ABYSSAL_RIFT",
                "HUNT_LICH_PHYLACTERY",
                "RECOVER_LOST_KNOWLEDGE",
                "PURGE_SHADOW_CELL",
                "FREE_THE_ENSLAVED",
            ):
                world_quest_picked = True
                break
        self.assertTrue(world_quest_picked)

        # Advance travel & quest resolution across years
        for yr in range(41, 65):
            w.year = yr
            update_adventuring_parties(w, random.Random(yr), emit, eng._kill_character)
        ev_types = {t for t, _, _ in ev_out}
        self.assertIn("QUEST_COMPLETED", ev_types)

    def test_world_driven_quest_board_generation_escalation_and_expiration(self) -> None:
        import random
        from simworld.adventurers import _try_form_party
        from simworld.fiends import _open_abyssal_rift, ensure_fiendish_factions, sign_infernal_pact
        from simworld.models import Biome, War
        from simworld.quests import (
            claim_best_quest_for_party,
            generate_world_quests,
            reopen_escalated_quest_after_tpk,
            serialize_active_quests,
        )

        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 120
        ensure_fiendish_factions(w)
        ev_out: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: ev_out.append((et, imp, sm))

        # Trigger all 7 world conditions simultaneously
        # 1. Demon Rift
        _open_abyssal_rift(w, random.Random(2), emit, "test rift")
        # 2. Lost ancient tech in a discovered ruin region
        from simworld.worldgen import create_region_for_tile

        w.lost_techs.add("gunpowder")
        ruin_tile = next(t for t in w.world_map.tiles if t.habitable)
        r_ruin = create_region_for_tile(w, ruin_tile, random.Random(1), set(), forced_name="Sunken Citadel")
        r_ruin.discovered = True
        r_ruin.settled_by = None
        r_ruin.relic_richness = 2.0
        r_ruin.buried_techs.add("gunpowder")
        # 3. Active Infernal Pact
        sign_infernal_pact(w, w.factions[2], None, "desperation", emit)
        # 4. Active Noble War
        w.wars[1] = War(1, 1, 3, 118, "territorial_conquest", active=True)
        # 5. Surging monster population
        any_zone = next(iter(w.eco_zones.values()))
        any_sp = next(iter(any_zone.apex_populations.keys()))
        any_zone.apex_populations[any_sp] = 85.0
        # 6. Coastal trade route attacked
        coastal_z = next((z for z in w.eco_zones.values() if z.biome == Biome.COASTAL), None)
        if coastal_z:
            coastal_z.trade_blocked_until = 140

        posted = generate_world_quests(w, random.Random(3), emit, force=True)
        self.assertGreaterEqual(posted, 6)
        qtypes = {q.quest_type for q in w.quests.values() if q.status == "OPEN"}
        self.assertIn("SEAL_ABYSSAL_RIFT", qtypes)
        self.assertIn("RECOVER_LOST_KNOWLEDGE", qtypes)
        self.assertIn("FREE_THE_ENSLAVED", qtypes)
        self.assertIn("HUNT_THE_BEAST", qtypes)
        self.assertIn("PROTECT_TRADE_ROUTE", qtypes)
        self.assertTrue("NOBLE_RESCUE" in qtypes or "NOBLE_ASSASSINATION" in qtypes)

        # Claim -> TPK Escalation -> Reopened with higher urgency & failed_attempts == 1
        party = _try_form_party(w, random.Random(7), emit)
        assert party is not None
        claimed = claim_best_quest_for_party(w, party, party_tier=3, rng=random.Random(8), emit=emit)
        self.assertIsNotNone(claimed)
        assert claimed is not None
        self.assertEqual(claimed.status, "CLAIMED")
        self.assertGreater(len(serialize_active_quests(w)), 0)

        reopen_escalated_quest_after_tpk(w, claimed.id, party.name, emit)
        self.assertEqual(claimed.status, "OPEN")
        self.assertEqual(claimed.failed_attempts, 1)
        self.assertIn("QUEST_ESCALATED", [t for t, _, _ in ev_out])

        # Expiration when unanswered past expires_year
        w.year = claimed.expires_year + 2
        generate_world_quests(w, random.Random(9), emit, force=True)
        self.assertEqual(claimed.status, "EXPIRED")

    def test_legendary_artifacts_forging_looting_millennia_burial_and_biography(self) -> None:
        import random
        import tempfile
        from pathlib import Path
        from simworld.artifacts import (
            bury_artifacts_on_city_razed,
            forge_legendary_artifact,
            get_faction_artifact_diplomacy_bonus,
            get_faction_artifact_military_bonus,
            get_settlement_artifact_defense_bonus,
            get_settlement_artifact_research_bonus,
            loot_artifacts_on_city_sack,
            transfer_artifacts_on_succession,
            try_rediscover_buried_artifact,
        )
        from simworld.storage import load_artifacts, save_simulation
        from simworld.worldgen import spawn_character

        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 150
        ev_out: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: ev_out.append((et, imp, sm))

        towns = w.living_settlements()
        s_origin = towns[0]
        s_conqueror = next(s for s in towns if s.faction_id != s_origin.faction_id)
        s_finder = next(s for s in towns if s.race != s_origin.race and s.id not in (s_origin.id, s_conqueror.id))
        ruler = w.characters[s_origin.ruler_id]
        assert ruler is not None

        # 1. Forge Heroic Blade + Cursed Grimoire & verify mechanical bonuses
        blade = forge_legendary_artifact(
            w, s_origin, ruler, "Blade", "upon slaying a demon lord", random.Random(1), emit, is_cursed=False
        )
        tome = forge_legendary_artifact(
            w, s_origin, ruler, "Grimoire", "during a Forbidden Ritual", random.Random(2), emit, is_cursed=True
        )
        assert blade is not None and tome is not None
        self.assertFalse(blade.is_cursed)
        self.assertTrue(tome.is_cursed)
        self.assertGreater(get_faction_artifact_military_bonus(w, s_origin.faction_id, vs_fiend_or_undead=True), 0.40)
        self.assertGreater(get_settlement_artifact_research_bonus(w, s_origin.id), 0.35)
        self.assertLess(get_faction_artifact_diplomacy_bonus(w, s_origin.faction_id), 0.0)

        # 2. Dynastic succession transfer
        w.year = 210
        heir = spawn_character(w, house="NewHouse", subrace_id=s_origin.subrace_id, age=24, parent_id=None, settlement_id=s_origin.id, role="RULER", rng=random.Random(3))
        transfer_artifacts_on_succession(w, s_origin, ruler, heir)
        self.assertEqual(blade.holder_character_id, heir.id)
        self.assertEqual(blade.history[-1]["event"], "INHERITED")

        # 3. Looting on city sack
        w.year = 320
        win_fac = w.factions[s_conqueror.faction_id]
        win_cmd = w.characters.get(s_conqueror.ruler_id) if s_conqueror.ruler_id else None
        looted = loot_artifacts_on_city_sack(w, s_origin, win_fac, s_conqueror, win_cmd, emit)
        self.assertEqual(len(looted), 2)
        self.assertEqual(blade.holder_settlement_id, s_conqueror.id)
        self.assertEqual(blade.times_looted, 1)
        self.assertEqual(get_settlement_artifact_defense_bonus(w, s_origin.id), 0.0)

        # 4. Burial beneath ruins on city destruction
        w.year = 500
        buried = bury_artifacts_on_city_razed(w, s_conqueror, "the Great Dragon Migration", emit)
        self.assertEqual(len(buried), 2)
        self.assertEqual(blade.status, "BURIED")
        self.assertEqual(blade.buried_year, 500)

        # 5. Cross-race rediscovery 3,000 years later!
        w.year = 3500
        found = try_rediscover_buried_artifact(
            w,
            finder_settlement=s_finder,
            finder_label=f"explorers of {s_finder.name}",
            finder_race=s_finder.race,
            rng=random.Random(4),
            emit=emit,
            region_id=s_conqueror.region_id,
            min_burial_years=250,
            prob=1.0,
        )
        self.assertIsNotNone(found)
        assert found is not None
        self.assertEqual(found.id, blade.id)
        self.assertEqual(found.status, "HELD")
        self.assertEqual(found.holder_settlement_id, s_finder.id)
        self.assertEqual(found.longest_burial_years, 3000)
        events_seq = [h["event"] for h in found.history]
        self.assertEqual(events_seq, ["FORGED", "INHERITED", "LOOTED", "BURIED", "REDISCOVERED"])
        self.assertIn(s_finder.race, found.history[-1]["detail"])

        # 6. SQLite persistence & load_artifacts roundtrip
        res = eng.run()
        # Attach our crafted artifact into result.world and persist
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "art_test.db"
            save_simulation(res, db_path, export_jsonl=False)
            loaded = load_artifacts(db_path)
            self.assertGreaterEqual(len(loaded), 2)
            loaded_blade = next(a for a in loaded if a["id"] == blade.id)
            self.assertEqual(loaded_blade["name"], blade.name)
            self.assertEqual(loaded_blade["longest_burial_years"], 3000)
            self.assertEqual(len(loaded_blade["history"]), 5)

    def test_trade_routes_dependencies_kraken_blockade_domino_and_reopen(self) -> None:
        import random
        import tempfile
        from pathlib import Path
        from simworld.ecology import get_eco_zone
        from simworld.models import Biome
        from simworld.quests import generate_world_quests
        from simworld.storage import load_trade_routes, save_simulation
        from simworld.trade import (
            establish_trade_route,
            get_settlement_trade_food_modifier,
            reopen_trade_route_by_heroes,
            serialize_active_trade_routes,
            serialize_settlement_trade_io,
            update_trade_routes,
        )
        from simworld.warfare import declare_war

        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 100
        ev_out: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: ev_out.append((et, imp, sm))

        towns = w.living_settlements()
        forest_city = next((s for s in towns if s.biome == Biome.FOREST), towns[0])
        coastal_city = next((s for s in towns if s.biome == Biome.COASTAL and s.id != forest_city.id), None)
        if coastal_city is None:
            coastal_city = next(s for s in towns if s.id != forest_city.id)
            coastal_city.biome = Biome.COASTAL
        forest_city.biome = Biome.FOREST

        # 1. Establish Duskwood sea lane from Forest -> Coastal
        base_def = coastal_city.defense_level
        route = establish_trade_route(w, forest_city, coastal_city, emit)
        self.assertIsNotNone(route)
        assert route is not None
        self.assertEqual(route.commodity, "duskwood")
        self.assertEqual(route.route_mode, "SEA")
        self.assertGreater(coastal_city.trade_defense_bonus, 1.0)
        self.assertGreaterEqual(coastal_city.defense_level, base_def)
        self.assertEqual(len(serialize_active_trade_routes(w)), 1)

        # 2. Grow dependency over decades of active trade
        route.dependency = 0.85
        route.active_years = 30
        imps, exps = serialize_settlement_trade_io(w, coastal_city.id)
        self.assertTrue(any("[DEPENDENT]" in s for s in imps))

        # 3. Trigger a Kraken maritime blockade on the Coastal EcoZone -> Domino Supply Shock!
        ez = get_eco_zone(w, coastal_city.x, coastal_city.y, coastal_city.biome)
        self.assertIsNotNone(ez)
        assert ez is not None
        ez.trade_blocked_until = w.year + 15

        w.year = 102
        update_trade_routes(w, random.Random(7), emit, declare_war)
        self.assertEqual(route.status, "DISRUPTED")
        self.assertIn("Kraken", route.disruption_cause or "")
        self.assertGreater(coastal_city.trade_shock_years, 0)
        self.assertGreater(coastal_city.trade_unrest, 20.0)
        self.assertLess(coastal_city.trade_defense_bonus, 0.0)
        self.assertLess(get_settlement_trade_food_modifier(w, coastal_city), 0.0)
        ev_types = {t for t, _, _ in ev_out}
        self.assertIn("TRADE_ROUTE_DISRUPTED", ev_types)
        self.assertIn("TRADE_SUPPLY_SHOCK", ev_types)

        # 4. World-driven Quest Board automatically posts PROTECT_TRADE_ROUTE for the severed route
        generate_world_quests(w, random.Random(9), emit, force=True)
        route_quests = [q for q in w.quests.values() if q.quest_type == "PROTECT_TRADE_ROUTE" and q.target_id == f"route:{route.id}"]
        self.assertEqual(len(route_quests), 1)

        # 5. Adventuring Party reopens the route -> Shock cleared & defense restored!
        ok = reopen_trade_route_by_heroes(w, route.id, "The Silver Wolves", emit)
        self.assertTrue(ok)
        self.assertEqual(route.status, "ACTIVE")
        self.assertEqual(coastal_city.trade_shock_years, 0)
        self.assertGreater(coastal_city.trade_defense_bonus, 1.0)

        # 6. SQLite persistence roundtrip
        res = eng.run()
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "trade_test.db"
            save_simulation(res, db_path, export_jsonl=False)
            loaded = load_trade_routes(db_path)
            self.assertGreaterEqual(len(loaded), 1)
            loaded_r = next(r for r in loaded if r["id"] == route.id)
            self.assertEqual(loaded_r["commodity"], "duskwood")
            self.assertEqual(loaded_r["disruptions_count"], 1)

    def test_living_dungeons_persistent_ruins_layers_rediscovery_and_awakened_threats(self) -> None:
        import random
        import tempfile
        from pathlib import Path
        from simworld.artifacts import bury_artifacts_on_city_razed, forge_legendary_artifact
        from simworld.dungeons import (
            create_living_dungeon_from_ruin,
            delve_living_dungeon,
            serialize_living_dungeons,
        )
        from simworld.storage import load_dungeons, save_simulation

        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 200
        ev_out: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: ev_out.append((et, imp, sm))

        towns = w.living_settlements()
        s_doomed = towns[0]
        s_delver = next(s for s in towns if s.race != s_doomed.race and s.id != s_doomed.id)
        ruler = w.characters[s_doomed.ruler_id]

        # Give doomed city lost tech, an Infernal Pact, and a Legendary Artifact
        s_doomed.known_techs.add("gunpowder")
        s_doomed.has_infernal_pact = True
        w.lost_techs.add("gunpowder")
        s_delver.known_techs.discard("gunpowder")
        art = forge_legendary_artifact(w, s_doomed, ruler, "Grimoire", "before the fall", random.Random(1), emit)
        assert art is not None

        # Destroy city -> becomes permanent Living Dungeon with ABYSSAL_SEAL + buried artifact + gunpowder!
        bury_artifacts_on_city_razed(w, s_doomed, "an Abyssal Rift", emit)
        dungeon = create_living_dungeon_from_ruin(w, s_doomed, "an Abyssal Rift", emit)
        self.assertEqual(dungeon.status, "INTACT")
        self.assertEqual(dungeon.sealed_threat, "ABYSSAL_SEAL")
        self.assertIn("gunpowder", dungeon.buried_techs)
        self.assertTrue(any(d["id"] == dungeon.id for d in serialize_living_dungeons(w)))

        # Millennia later (Year 2400): different civilization delves Layer 1 -> Layer 2 -> Layer 3!
        w.year = 2400
        r1 = delve_living_dungeon(w, dungeon, s_delver, f"expedition of {s_delver.name}", s_delver.race, random.Random(2), emit)
        self.assertEqual(r1["layer"], 1)
        self.assertEqual(dungeon.status, "PARTIAL")

        w.year = 2500
        r2 = delve_living_dungeon(w, dungeon, s_delver, f"expedition of {s_delver.name}", s_delver.race, random.Random(3), emit)
        self.assertEqual(r2["layer"], 2)
        self.assertIn("gunpowder", s_delver.known_techs)
        self.assertNotIn("gunpowder", w.lost_techs)

        # Layer 3 Deep Sanctum -> breaches ABYSSAL_SEAL and tears open a new Abyssal Rift!
        w.year = 2600
        rifts_before = len(w.abyssal_rifts)
        # Seed chosen deterministically so rng.random() < breach_prob triggers the seal breach
        breached = False
        for try_seed in range(20):
            dungeon.layers_explored = 2
            dungeon.status = "PARTIAL"
            dungeon.sealed_threat_awakened = False
            r3 = delve_living_dungeon(w, dungeon, s_delver, f"expedition of {s_delver.name}", s_delver.race, random.Random(try_seed), emit, skill_bonus=0.0)
            if r3["threat_awakened"]:
                breached = True
                break
        self.assertTrue(breached)
        self.assertEqual(dungeon.status, "DEPLETED")
        self.assertTrue(dungeon.sealed_threat_awakened)
        self.assertGreater(len(w.abyssal_rifts), rifts_before)
        self.assertIn("DUNGEON_THREAT_AWAKENED", {t for t, _, _ in ev_out})

        # SQLite persistence roundtrip
        res = eng.run()
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "dungeon_test.db"
            save_simulation(res, db_path, export_jsonl=False)
            loaded = load_dungeons(db_path)
            self.assertGreaterEqual(len(loaded), 1)
            ld = next(d for d in loaded if d["id"] == dungeon.id)
            self.assertEqual(ld["sealed_threat"], "ABYSSAL_SEAL")
            self.assertTrue(ld["sealed_threat_awakened"])
            self.assertEqual(ld["layers_explored"], 3)

    def test_pantheon_10_domains_determinism_forgotten_celestial_coupling_schism_and_cult(self) -> None:
        import random
        import tempfile
        from pathlib import Path
        from simworld.celestials import _try_spawn_celestial_host
        from simworld.extractor import format_pantheon_chronicle
        from simworld.fiends import _open_abyssal_rift
        from simworld.pantheon import (
            ALL_DOMAIN_IDS,
            _check_faith_schisms,
            get_faction_faith_diplomacy_offset,
            get_good_divine_power_multiplier,
            handle_mass_casualty_faith_shock,
            is_celestial_purge_mode,
            recompute_pantheon_ranks,
        )
        from simworld.storage import load_pantheon, save_simulation

        # 1. Determinism across identical seeds with all 10 domains loaded
        r_a = SimulationEngine(SimulationConfig(seed=77, years=300)).run()
        r_b = SimulationEngine(SimulationConfig(seed=77, years=300)).run()
        self.assertEqual(len(r_a.world.pantheon), 10)
        self.assertEqual(set(r_a.world.pantheon.keys()), set(ALL_DOMAIN_IDS))
        self.assertEqual(
            {k: (d.divine_rank, d.worshiper_count, tuple(d.schism_sects)) for k, d in r_a.world.pantheon.items()},
            {k: (d.divine_rank, d.worshiper_count, tuple(d.schism_sects)) for k, d in r_b.world.pantheon.items()},
        )

        # 2. Wiping out LIGHT/LIFE drops rank to FORGOTTEN and measurably weakens celestials.py interventions
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 200
        ev_out: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: ev_out.append((et, imp, sm))

        towns = w.living_settlements()
        for idx, s in enumerate(towns):
            s.dominant_faith_id = "LIGHT" if idx % 2 == 0 else "LIFE"
            s.faith_sect = None
            s.is_apocalyptic_cult = False
        recompute_pantheon_ranks(w, emit=emit)
        strong_mult = get_good_divine_power_multiplier(w)
        self.assertGreater(strong_mult, 1.0)

        w.fiend_threat = 75.0
        _open_abyssal_rift(w, random.Random(1), emit, "test rift")
        strong_host = _try_spawn_celestial_host(w, random.Random(10), emit)
        assert strong_host is not None
        strong_strength = strong_host.strength
        strong_host.active = False

        # Wipe out all LIGHT & LIFE worship (shift cities to WAR & DARKNESS -> LIGHT/LIFE become FORGOTTEN!)
        for s in towns:
            s.dominant_faith_id = "WAR"
        recompute_pantheon_ranks(w, emit=emit)
        self.assertEqual(w.pantheon["LIGHT"].divine_rank, "FORGOTTEN")
        self.assertEqual(w.pantheon["LIFE"].divine_rank, "FORGOTTEN")
        self.assertIn("DEITY_FALLEN", {t for t, _, _ in ev_out})
        self.assertTrue(is_celestial_purge_mode(w))

        weak_mult = get_good_divine_power_multiplier(w)
        self.assertLess(weak_mult, strong_mult * 0.5)
        weak_host = _try_spawn_celestial_host(w, random.Random(10), emit)
        assert weak_host is not None
        self.assertLess(weak_host.strength, strong_strength * 0.5)

        # 3. Faith Schism (>=28% share + rival/opposing traits) & -45 heresy diplomacy penalty
        towns[0].rivals.add(towns[1].id)
        schism_fired = False
        for try_seed in range(25):
            w.pantheon["WAR"].last_schism_year = -200
            _check_faith_schisms(w, random.Random(try_seed), emit)
            if w.pantheon["WAR"].schism_sects:
                schism_fired = True
                break
        self.assertTrue(schism_fired)
        sect = w.pantheon["WAR"].schism_sects[0]
        self.assertEqual(get_faction_faith_diplomacy_offset(("WAR", None, False), ("WAR", None, False)), 15.0)
        self.assertEqual(get_faction_faith_diplomacy_offset(("WAR", None, False), ("WAR", sect, False)), -45.0)
        self.assertEqual(get_faction_faith_diplomacy_offset((None, None, True), ("WAR", None, False)), -50.0)

        # 4. Mass-casualty shock (>40% loss) spawns Apocalyptic Cult OR converts to DEATH + boosts DEATH surge
        got_cult = False
        got_death = False
        for try_seed in range(40):
            target = towns[0]
            target.is_apocalyptic_cult = False
            target.apocalyptic_cult_name = None
            target.dominant_faith_id = "WAR"
            out = handle_mass_casualty_faith_shock(
                w, target, 0.52, "a Corpse Bomb Fungus outbreak", random.Random(try_seed), emit
            )
            if out == "CULT":
                got_cult = True
            elif out == "DEATH":
                got_death = True
            if got_cult and got_death:
                break
        self.assertTrue(got_cult)
        self.assertTrue(got_death)
        self.assertGreater(w.death_devotion_surge_until, w.year)
        self.assertIn("APOCALYPTIC_CULT_BORN", {t for t, _, _ in ev_out})

        # 5. SQLite persistence + extractor pantheon chronicle roundtrip
        res = eng.run()
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "pantheon_test.db"
            save_simulation(res, db_path, export_jsonl=False)
            loaded = load_pantheon(db_path)
            self.assertEqual(len(loaded), 10)
            chron = format_pantheon_chronicle(db_path)
            self.assertIn("10-DOMAIN PANTHEON CHRONICLE", chron)

    def test_dynamic_ages_segmentation_naming_export_and_cli(self) -> None:
        import json
        import tempfile
        from pathlib import Path
        from simworld.extractor import (
            extract_dynamic_ages,
            extract_dynamic_ages_from_events,
            format_ages_report,
        )
        from simworld.storage import export_web_json, save_simulation

        # 1. Synthetic multi-cluster 4,000-year chronicle -> distinct named eras covering 0..4000 seamlessly
        synthetic = [
            {"year": 120, "event_type": "DRAGON_MIGRATION_BURN", "impact_score": 9, "summary": "Wyrms burned the coast."},
            {"year": 240, "event_type": "ELDER_WYRM_SURGE", "impact_score": 10, "summary": "Elder Wyrm Surge."},
            {"year": 420, "event_type": "DRAGONBOND_FORGED", "impact_score": 10, "summary": "First Dragonbond forged."},
            {"year": 1150, "event_type": "ABYSSAL_RIFT_OPENED", "impact_score": 10, "summary": "Abyssal Rift opened."},
            {"year": 1300, "event_type": "BLOOD_WAR_CLASH", "impact_score": 9, "summary": "Infernal legions clashed."},
            {"year": 1520, "event_type": "CELESTIAL_HOST_DESCENDED", "impact_score": 10, "summary": "Celestial Host descended."},
            {"year": 2250, "event_type": "TRADE_ROUTE_ESTABLISHED", "impact_score": 7, "summary": "Duskwood route opened."},
            {"year": 2400, "event_type": "TRADE_ROUTE_RESTORED", "impact_score": 7, "summary": "Sea lanes restored."},
            {"year": 2650, "event_type": "ALLIANCE_FORMED", "impact_score": 8, "summary": "Great trade league signed."},
            {"year": 3300, "event_type": "SPELLPLAGUE_TRIGGERED", "impact_score": 10, "summary": "The Weave shattered."},
            {"year": 3500, "event_type": "DEAD_MAGIC_ZONE_FORMED", "impact_score": 9, "summary": "Dead Magic Zone formed."},
        ]
        ages = extract_dynamic_ages_from_events(synthetic, 4000)
        self.assertGreaterEqual(len(ages), 4)
        self.assertEqual(ages[0]["startYear"], 0)
        self.assertEqual(ages[-1]["endYear"], 4000)
        themes = {a["theme"] for a in ages}
        self.assertIn("EMBERS", themes)
        self.assertIn("BLOOD_WAR", themes)
        self.assertIn("TRADE", themes)
        self.assertIn("SPELLPLAGUE", themes)
        # Verify continuous non-overlapping coverage & unique era names
        names = [a["name"] for a in ages]
        self.assertEqual(len(names), len(set(names)))
        for prev, nxt in zip(ages, ages[1:]):
            self.assertEqual(prev["endYear"], nxt["startYear"])

        # 2. Full DB + Web JSON export roundtrip + CLI report formatter
        res = SimulationEngine(SimulationConfig(seed=42, years=1200)).run()
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "ages_test.db"
            json_path = Path(td) / "ages_test_web.json"
            save_simulation(res, db_path, export_jsonl=False)
            export_web_json(res, json_path)

            db_ages = extract_dynamic_ages(db_path)
            self.assertGreaterEqual(len(db_ages), 2)
            self.assertEqual(db_ages[0]["startYear"], 0)
            self.assertEqual(db_ages[-1]["endYear"], res.years_simulated)

            bundle = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertIn("ages", bundle["metadata"])
            self.assertGreaterEqual(len(bundle["metadata"]["ages"]), 2)

            report = format_ages_report(db_path)
            self.assertIn("DYNAMIC AGES OF THE CONTINENT", report)

    def test_magic_ecosystem_ley_lines_academies_orders_mythals_and_wild_magic(self) -> None:
        import random
        import tempfile
        from pathlib import Path
        from simworld.extractor import format_magic_report
        from simworld.magic import (
            compute_ley_flux,
            has_active_mythal,
            is_in_wild_magic_zone,
            shatter_mythals_on_spellplague,
            sync_settlement_ley_and_mythal,
            trigger_magical_catastrophe,
            update_magic_ecosystem_5y,
        )
        from simworld.storage import load_magic_ecosystem, save_simulation

        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 50
        ev_out: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: ev_out.append((et, imp, sm))

        # 1. Deterministic Ley Lines & Ley Nexuses exist on the 60x60 map
        self.assertEqual(len(w.ley_lines), 4)
        self.assertGreaterEqual(len(w.ley_nexuses), 2)
        nx, ny, _ = w.ley_nexuses[0]

        # 2. Place a city directly on a Ley Nexus -> high ley_flux, separate arcane_level grows,
        #    attracting Mage Migration, Magical Academy, Arcane Order, and Mythal!
        s = w.living_settlements()[0]
        s.x = nx
        s.y = ny
        s.population = 500
        s.arcane_level = 2.0
        sync_settlement_ley_and_mythal(w, s)
        self.assertGreater(s.ley_flux, 0.85)
        self.assertEqual(compute_ley_flux(w, nx, ny), s.ley_flux)

        for yr in range(55, 650, 5):
            w.year = yr
            update_magic_ecosystem_5y(w, random.Random(yr), emit)
            if s.has_academy and s.arcane_order_id and s.has_mythal:
                break

        self.assertTrue(s.has_academy)
        self.assertIsNotNone(s.arcane_order_id)
        self.assertTrue(s.has_mythal)
        self.assertTrue(has_active_mythal(w, s))
        self.assertEqual(s.mythal_defense_bonus, 3.0)
        ev_types = {t for t, _, _ in ev_out}
        self.assertIn("MAGICAL_ACADEMY_FOUNDED", ev_types)
        self.assertIn("ARCANE_ORDER_FOUNDED", ev_types)
        self.assertIn("MYTHAL_WOVEN", ev_types)

        # 3. Failed Academy experiment -> Magical Catastrophe -> Wild Magic Zone & Wild Surges
        wmz = trigger_magical_catastrophe(w, s, "Failed Ley ritual", random.Random(5), emit)
        self.assertTrue(wmz.active)
        self.assertIsNotNone(is_in_wild_magic_zone(w, s.x, s.y))
        self.assertIn("MAGICAL_CATASTROPHE", {t for t, _, _ in ev_out})
        self.assertIn("WILD_MAGIC_ZONE_FORMED", {t for t, _, _ in ev_out})

        # 4. Spellplague can shatter Mythals
        s.has_mythal = True
        s.mythal_name = "Test Mythal"
        shattered = 0
        for try_seed in range(20):
            s.has_mythal = True
            shattered = shatter_mythals_on_spellplague(w, random.Random(try_seed), emit)
            if shattered > 0:
                break
        self.assertGreater(shattered, 0)
        self.assertIn("MYTHAL_SHATTERED", {t for t, _, _ in ev_out})

        # 5. SQLite persistence + CLI magic report roundtrip
        res = eng.run()
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "magic_test.db"
            save_simulation(res, db_path, export_jsonl=False)
            loaded = load_magic_ecosystem(db_path)
            self.assertEqual(len(loaded["ley_lines"]), 4)
            self.assertGreaterEqual(len(loaded["arcane_orders"]), 1)
            self.assertGreaterEqual(len(loaded["wild_magic_zones"]), 1)
            rep = format_magic_report(db_path)
            self.assertIn("ARCANE MAGIC ECOSYSTEM", rep)

    def test_independent_guilds_8_types_supra_kingdom_actions_rivalries_and_records(self) -> None:
        import random
        import tempfile
        from pathlib import Path
        from simworld.extractor import format_guilds_report
        from simworld.guilds import (
            ALL_GUILD_TYPES,
            _execute_guild_action,
            _sync_inter_guild_diplomacy,
            found_guild,
            serialize_settlement_guilds,
            update_guilds_5y,
        )
        from simworld.storage import load_guilds, save_simulation

        # 1. Verify all 8 institutional types exist in catalog
        expected_types = {
            "ADVENTURERS_GUILD",
            "MERCHANT_GUILD",
            "MAGES_GUILD",
            "THIEVES_GUILD",
            "KNIGHTLY_ORDER",
            "ASSASSIN_BROTHERHOOD",
            "DRUID_CIRCLE",
            "RELIGIOUS_ORDER",
        }
        self.assertEqual(set(ALL_GUILD_TYPES), expected_types)

        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 60
        ev_out: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: ev_out.append((et, imp, sm))

        towns = w.living_settlements()
        # Found all missing guild types across multiple distinct kingdoms
        present = {g.guild_type for g in w.guilds.values()}
        for idx, gt in enumerate(sorted(expected_types - present)):
            found_guild(w, gt, towns[idx % len(towns)], random.Random(10 + idx), emit=emit)
        self.assertEqual({g.guild_type for g in w.guilds.values()}, expected_types)

        # Give multi-kingdom chapter territory to Merchant, Mages, Assassin, Thieves
        merchant = next(g for g in w.guilds.values() if g.guild_type == "MERCHANT_GUILD")
        mages = next(g for g in w.guilds.values() if g.guild_type == "MAGES_GUILD")
        assassin = next(g for g in w.guilds.values() if g.guild_type == "ASSASSIN_BROTHERHOOD")
        thieves = next(g for g in w.guilds.values() if g.guild_type == "THIEVES_GUILD")
        for g in (merchant, mages, assassin, thieves):
            g.territory_settlement_ids.update({towns[0].id, towns[1].id})
        merchant.resources = 500.0
        self.assertGreaterEqual(len(serialize_settlement_guilds(w, towns[0].id)), 4)

        # 2. Trigger Mages Guild Royal Defiance & Assassin Brotherhood Regicide
        towns[0].zealotry = 50.0
        for try_seed in range(60):
            _execute_guild_action(w, mages, random.Random(try_seed), emit, eng._kill_character)
            if "GUILD_DEFIANCE" in {t for t, _, _ in ev_out}:
                break
        self.assertIn("GUILD_DEFIANCE", {t for t, _, _ in ev_out})

        target_ruler = w.characters[towns[1].ruler_id]
        assert target_ruler is not None
        target_ruler.is_lich = False
        target_ruler.is_chosen = False
        for try_seed in range(120):
            if not target_ruler.alive:
                break
            _execute_guild_action(w, assassin, random.Random(try_seed), emit, eng._kill_character)
        self.assertIn("GUILD_ASSASSINATION", {t for t, _, _ in ev_out})

        # 3. Trigger Inter-Guild Alliances & Guild Wars + 5-year leader/expansion tick
        for try_seed in range(80):
            _sync_inter_guild_diplomacy(w, random.Random(try_seed), emit)
            types_now = {t for t, _, _ in ev_out}
            if "GUILD_ALLIANCE" in types_now and "GUILD_WAR" in types_now:
                break
        self.assertIn("GUILD_ALLIANCE", {t for t, _, _ in ev_out})
        self.assertIn("GUILD_WAR", {t for t, _, _ in ev_out})
        w.year = 125
        update_guilds_5y(w, random.Random(5), emit, eng._kill_character)
        self.assertGreaterEqual(len(assassin.historical_records), 2)

        # 4. SQLite persistence & CLI report roundtrip
        res = eng.run()
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "guilds_test.db"
            save_simulation(res, db_path, export_jsonl=False)
            loaded = load_guilds(db_path)
            self.assertEqual(len(loaded), 8)
            rep = format_guilds_report(db_path, limit=8)
            self.assertIn("INDEPENDENT GUILDS & INSTITUTIONS", rep)

    def test_urban_development_tiers_buildings_bonuses_decline_and_sack_damage(self) -> None:
        import json
        import random
        import sqlite3
        import tempfile
        from pathlib import Path
        from simworld.models import Biome
        from simworld.storage import save_simulation
        from simworld.urban import (
            construct_building,
            damage_buildings_on_sack,
            evaluate_urban_tier_transition,
            get_faction_urban_military_bonus,
            get_settlement_urban_food_bonus,
            get_settlement_urban_research_bonus,
        )

        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 50
        ev_out: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: ev_out.append((et, imp, sm))

        s = w.living_settlements()[0]
        s.biome = Biome.COASTAL
        s.buildings.clear()
        s.has_academy = False
        s.population = 120
        s.urban_tier = "Hamlet"

        # 1. Hamlet cannot build Village+ buildings yet
        self.assertFalse(construct_building(w, s, "market", emit))

        # 2. Hamlet -> Village -> Town -> City progression
        s.population = 320
        self.assertEqual(evaluate_urban_tier_transition(w, s, emit), "UPGRADED")
        self.assertEqual(s.urban_tier, "Village")
        self.assertTrue(construct_building(w, s, "market", emit))
        self.assertTrue(construct_building(w, s, "harbor", emit))
        self.assertFalse(construct_building(w, s, "academy", emit))  # requires Town+

        s.population = 1200
        self.assertEqual(evaluate_urban_tier_transition(w, s, emit), "UPGRADED")
        self.assertEqual(s.urban_tier, "Town")
        self.assertTrue(construct_building(w, s, "barracks", emit))
        self.assertTrue(construct_building(w, s, "temple", emit))
        self.assertTrue(construct_building(w, s, "academy", emit))
        self.assertTrue(s.has_academy)

        s.population = 3500
        self.assertEqual(evaluate_urban_tier_transition(w, s, emit), "UPGRADED")
        self.assertEqual(s.urban_tier, "City")
        self.assertIn("SETTLEMENT_UPGRADED", {t for t, _, _ in ev_out})

        # 3. Verify non-coastal cannot build harbor & all bonuses work
        inland = next(st for st in w.living_settlements() if st.id != s.id)
        inland.biome = Biome.PLAINS
        inland.urban_tier = "City"
        self.assertFalse(construct_building(w, inland, "harbor", emit))

        self.assertGreaterEqual(get_settlement_urban_food_bonus(s), 0.22)
        self.assertEqual(get_settlement_urban_research_bonus(s), 0.18)
        self.assertGreater(get_faction_urban_military_bonus(w, s.faction_id), 0.0)
        self.assertGreaterEqual(s.urban_defense_bonus, 1.4)

        # 4. Urban decline hysteresis (City -> Town only below 1650)
        s.population = 2000
        self.assertIsNone(evaluate_urban_tier_transition(w, s, emit))
        self.assertEqual(s.urban_tier, "City")
        s.population = 1400
        self.assertEqual(evaluate_urban_tier_transition(w, s, emit), "DECLINED")
        self.assertEqual(s.urban_tier, "Town")

        # 5. Sack damage can destroy an urban building
        destroyed = None
        for try_seed in range(25):
            destroyed = damage_buildings_on_sack(w, s, "enemy siege", random.Random(try_seed), emit)
            if destroyed:
                break
        self.assertIsNotNone(destroyed)
        self.assertIn("BUILDING_DESTROYED", {t for t, _, _ in ev_out})

        # 6. SQLite persistence roundtrip
        res = eng.run()
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "urban_test.db"
            save_simulation(res, db_path, export_jsonl=False)
            conn = sqlite3.connect(db_path)
            row = conn.execute("SELECT urban_tier, buildings_json FROM settlements WHERE id = ?", (s.id,)).fetchone()
            conn.close()
            self.assertIsNotNone(row)
            assert row is not None
            self.assertIn(row[0], ("Hamlet", "Village", "Town", "City"))
            self.assertGreaterEqual(len(json.loads(row[1])), 3)

    def test_noble_houses_marriages_claims_regency_usurpation_disputes_and_court_assassination(self) -> None:
        import random
        import tempfile
        from pathlib import Path
        from simworld.diplomacy import get_or_create_relation
        from simworld.extractor import format_houses_report
        from simworld.nobility import (
            _step_active_regencies,
            _step_court_assassinations,
            begin_regency_if_minor,
            check_foreign_inheritance_claim_on_extinction,
            ensure_noble_house,
            forge_marriage_alliance,
            get_house_diplomacy_offset,
            grant_inheritance_claim,
            handle_succession_dispute_among_heirs,
            register_house_rivalry,
        )
        from simworld.storage import load_noble_houses, save_simulation
        from simworld.warfare import declare_war

        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 120
        ev_out: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: ev_out.append((et, imp, sm))

        factions = sorted(w.living_factions(), key=lambda f: f.id)
        self.assertGreaterEqual(len(factions), 3)
        fa, fb, fc = factions[0], factions[1], factions[2]

        # 1. Royal Marriage Alliance (+22 diplo, +18 house offset, reciprocal Inheritance Claims)
        rel_ab = get_or_create_relation(w, fa.id, fb.id)
        rel_ab.score = 20.0
        ok = forge_marriage_alliance(w, fa, fb, emit)
        self.assertTrue(ok)
        self.assertGreaterEqual(rel_ab.score, 40.0)
        self.assertEqual(get_house_diplomacy_offset(w, fa.ruling_house, fb.ruling_house), 18.0)
        cap_b = w.settlements[fb.capital_settlement_id]
        claims_on_b = [c for c in w.inheritance_claims.values() if c.active and c.target_settlement_id == cap_b.id]
        self.assertEqual(len(claims_on_b), 1)
        self.assertIn("MARRIAGE_ALLIANCE", {t for t, _, _ in ev_out})

        # 2. Foreign Inheritance Claim on extinction -> Personal Union (peaceful inheritance)
        union_fac = None
        for try_seed in range(25):
            claims_on_b[0].active = True
            claims_on_b[0].pressed = False
            cap_b.faction_id = fb.id
            union_fac = check_foreign_inheritance_claim_on_extinction(
                w, cap_b, fb.ruling_house, random.Random(try_seed), emit, declare_war
            )
            if union_fac is not None:
                break
        self.assertIsNotNone(union_fac)
        self.assertEqual(cap_b.faction_id, fa.id)
        self.assertIn("INHERITANCE_CLAIMED", {t for t, _, _ in ev_out})

        # 3. Regency on underage heir & Regent Usurpation -> House Rivalry (-20 diplo offset)
        cap_c = w.settlements[fc.capital_settlement_id]
        minor_heir = eng._spawn_and_register_char(
            w,
            house=fc.ruling_house,
            subrace_id=cap_c.subrace_id,
            age=6,
            parent_id=fc.ruler_id,
            settlement_id=cap_c.id,
            role="RULER",
            rng=random.Random(1),
        )
        cap_c.ruler_id = minor_heir.id
        reg_started = begin_regency_if_minor(w, cap_c, minor_heir, random.Random(2), emit)
        self.assertTrue(reg_started)
        self.assertIsNotNone(cap_c.regent_name)
        self.assertIn("REGENCY_BEGUN", {t for t, _, _ in ev_out})

        cap_c.regent_ambition = 0.95
        cap_c.regent_house = "Ironhand"
        usurped = False
        for try_seed in range(60):
            if not minor_heir.alive:
                usurped = True
                break
            _step_active_regencies(
                w, random.Random(try_seed), emit, eng._kill_character, eng._spawn_and_register_char
            )
        self.assertTrue(usurped or not minor_heir.alive)
        self.assertIn("REGENT_USURPATION", {t for t, _, _ in ev_out})
        self.assertEqual(get_house_diplomacy_offset(w, fc.ruling_house, "Ironhand"), -20.0)

        # 4. Succession Dispute among rival heirs
        cap_a = w.settlements[fa.capital_settlement_id]
        ruler_a = w.characters[cap_a.ruler_id]
        ambitious_sib = eng._spawn_and_register_char(
            w,
            house=ruler_a.house,
            subrace_id=cap_a.subrace_id,
            age=24,
            parent_id=ruler_a.parent_id,
            settlement_id=cap_a.id,
            role="HEIR",
            rng=random.Random(5),
        )
        ambitious_sib.traits["ambition"] = 0.92
        dispute_fired = False
        for try_seed in range(40):
            ambitious_sib.house = ruler_a.house
            handle_succession_dispute_among_heirs(
                w, cap_a, ruler_a, [ambitious_sib], random.Random(try_seed), emit
            )
            if ambitious_sib.house != ruler_a.house:
                dispute_fired = True
                break
        self.assertTrue(dispute_fired)
        self.assertIn("SUCCESSION_DISPUTE", {t for t, _, _ in ev_out})

        # 5. Court Assassination plot between rival houses
        ruler_a.traits["cunning"] = 0.92
        fc_ruler = w.characters[cap_c.ruler_id]
        fc.ruler_id = fc_ruler.id
        fc.ruling_house = fc_ruler.house
        fc_ruler.traits["cunning"] = 0.25
        register_house_rivalry(w, fa.ruling_house, fc.ruling_house, "border betrayal", emit, cap_c.id)
        plot_fired = False
        for try_seed in range(60):
            before = len(ev_out)
            _step_court_assassinations(w, random.Random(try_seed), emit, eng._kill_character)
            if len(ev_out) > before:
                plot_fired = True
                break
        self.assertTrue(plot_fired)
        self.assertTrue(bool({"COURT_ASSASSINATION", "ASSASSINATION_FOILED"} & {t for t, _, _ in ev_out}))

        # 6. SQLite persistence + CLI report roundtrip
        grant_inheritance_claim(w, fa.ruling_house, cap_c, "dynastic claim")
        ensure_noble_house(w, fa.ruling_house)
        res = eng.run()
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "houses_test.db"
            save_simulation(res, db_path, export_jsonl=False)
            loaded = load_noble_houses(db_path)
            self.assertGreaterEqual(len(loaded), 3)
            report = format_houses_report(db_path, limit=10)
            self.assertIn("NOBLE HOUSES & COURT INTRIGUE", report)

    def test_migration_refugees_war_disaster_persecution_economic_and_cultural_exchange(self) -> None:
        import json
        import random
        import sqlite3
        import tempfile
        from pathlib import Path
        from simworld.diplomacy import get_or_create_relation
        from simworld.extractor import format_migrations_report
        from simworld.migrations import (
            execute_migration_wave,
            get_settlement_cultural_research_bonus,
            serialize_recent_migrations,
            trigger_crisis_refugees,
            update_migrations_5y,
        )
        from simworld.storage import load_migration_waves, save_simulation

        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 150
        ev_out: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: ev_out.append((et, imp, sm))

        towns = sorted(w.living_settlements(), key=lambda s: s.id)
        origin = towns[0]
        host = next(s for s in towns if s.race != origin.race and s.id != origin.id)
        origin.population = 900
        host.population = 400
        host.urban_tier = "City"
        host.buildings.update({"market", "harbor", "academy"})
        host.food = 1200.0
        origin.known_techs.add("gunpowder")
        host.known_techs.discard("gunpowder")
        rel = get_or_create_relation(w, origin.faction_id, host.faction_id)
        rel.score = 45.0
        host_ruler = w.characters[host.ruler_id]
        host_ruler.traits["empathy"] = 0.85

        # 1. War Refugee Exodus -> accepted, builds Diaspora, Cultural Diversity, Refugee Strain & Cultural Exchange!
        wave = None
        for try_seed in range(30):
            ev_out.clear()
            origin.population = 900
            origin.last_migration_year = 0
            host.population = 400
            host.diaspora.clear()
            host.known_techs.discard("gunpowder")
            host.refugee_strain_years = 0
            w.migration_waves.clear()
            wave = trigger_crisis_refugees(
                w, origin, "WAR", "the siege of Ironhold", 0.25, random.Random(try_seed), emit
            )
            if wave is not None and wave.accepted and wave.cultural_exchange and wave.dest_settlement_id == host.id:
                break
        self.assertIsNotNone(wave)
        assert wave is not None
        self.assertTrue(wave.accepted)
        self.assertTrue(wave.cultural_exchange)
        self.assertIn(origin.race, host.diaspora)
        self.assertGreater(host.cultural_diversity, 0.20)
        self.assertEqual(host.minority_race, origin.race)
        self.assertGreater(host.refugee_strain_years, 0)
        self.assertGreater(get_settlement_cultural_research_bonus(host), 0.0)
        self.assertIn("gunpowder", host.known_techs)
        self.assertIn("REFUGEE_EXODUS", {t for t, _, _ in ev_out})
        self.assertIn("CULTURAL_EXCHANGE", {t for t, _, _ in ev_out})

        # 2. Xenophobic / hostile host turns away refugees (REFUGEES_TURNED_AWAY)
        host_ruler.traits["empathy"] = 0.12
        host.zealotry = 80.0
        rel.score = -60.0
        turned = False
        for try_seed in range(40):
            origin.population = 800
            origin.last_migration_year = 0
            execute_migration_wave(
                w, origin, "DISASTER", "volcanic ashfall", 120, random.Random(try_seed), emit
            )
            if "REFUGEES_TURNED_AWAY" in {t for t, _, _ in ev_out}:
                turned = True
                break
        self.assertTrue(turned)

        # 3. Periodic 5-year Persecution Exodus & Economic Migration
        host.zealotry = 85.0
        host.last_migration_year = 0
        host.population = 700
        host.diaspora[origin.race] = 160
        stagnant = next(s for s in towns if s.id not in (origin.id, host.id))
        stagnant.population = 450
        stagnant.food = 200.0
        stagnant.urban_tier = "Village"
        stagnant.last_migration_year = 0
        origin.urban_tier = "City"
        origin.buildings.add("market")
        origin.food = 2500.0
        origin.refugee_strain_years = 0
        origin.is_apocalyptic_cult = False

        w.year = 180
        saw_persecution = False
        saw_economic = False
        for try_seed in range(60):
            host.last_migration_year = 0
            host.diaspora[origin.race] = 160
            stagnant.last_migration_year = 0
            stagnant.population = 450
            update_migrations_5y(w, random.Random(try_seed), emit)
            ev_types = {t for t, _, _ in ev_out}
            if "PERSECUTION_EXODUS" in ev_types:
                saw_persecution = True
            if "ECONOMIC_MIGRATION" in ev_types:
                saw_economic = True
            if saw_persecution and saw_economic:
                break
        self.assertTrue(saw_persecution)
        self.assertTrue(saw_economic)
        self.assertGreaterEqual(len(serialize_recent_migrations(w, window_years=50)), 1)

        # 4. SQLite persistence + CLI report roundtrip
        res = eng.run()
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "migrations_test.db"
            save_simulation(res, db_path, export_jsonl=False)
            loaded = load_migration_waves(db_path)
            self.assertGreaterEqual(len(loaded), 2)
            conn = sqlite3.connect(db_path)
            row = conn.execute(
                "SELECT diaspora_json, cultural_diversity FROM settlements WHERE id = ?",
                (host.id,),
            ).fetchone()
            conn.close()
            self.assertIsNotNone(row)
            assert row is not None
            self.assertIsInstance(json.loads(row[0]), dict)
            report = format_migrations_report(db_path, limit=10)
            self.assertIn("MIGRATION WAVES & REFUGEE EXODUSES", report)

    def test_ancient_civilizations_primordial_ruins_languages_secrets_and_backfire(self) -> None:
        import random
        import tempfile
        from pathlib import Path
        from simworld.ancients import (
            advance_language_decipherment,
            get_faction_ancient_military_bonus,
            get_settlement_ancient_defense_bonus,
            get_settlement_ancient_research_bonus,
            get_settlement_wyrm_ward_bonus,
            trigger_premature_translation_backfire,
        )
        from simworld.dungeons import delve_living_dungeon, serialize_living_dungeons
        from simworld.extractor import format_ancients_report
        from simworld.storage import load_ancient_civilizations, save_simulation

        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 120
        ev_out: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: ev_out.append((et, imp, sm))

        # 1. Year-0 Pre-Timeline Ancient Civilizations, Primordial Ruins & Ancient Buried Artifacts
        self.assertEqual(len(w.ancient_civilizations), 4)
        primordial_dungeons = [d for d in w.dungeons.values() if d.is_primordial]
        self.assertEqual(len(primordial_dungeons), 4)
        for civ in w.ancient_civilizations.values():
            self.assertLess(civ.rise_year, civ.fall_year)
            self.assertLess(civ.fall_year, 0)
            self.assertIn(civ.ruin_dungeon_id, w.dungeons)
            self.assertIsNotNone(civ.artifact_id)
            assert civ.artifact_id is not None
            art = w.artifacts[civ.artifact_id]
            self.assertEqual(art.status, "BURIED")
            self.assertLess(art.origin_year, 0)
        self.assertTrue(any(d["isPrimordial"] for d in serialize_living_dungeons(w)))

        s = w.living_settlements()[0]

        # 2. Delving a Primordial Ruin advances Forgotten Language Decipherment
        civ_aether = w.ancient_civilizations["aether_spires"]
        ruin_aether = w.dungeons[civ_aether.ruin_dungeon_id]
        delve_living_dungeon(w, ruin_aether, s, f"scholars of {s.name}", s.race, random.Random(3), emit)
        self.assertGreater(civ_aether.decipher_progress, 0.0)
        self.assertIn("ANCIENT_INSCRIPTION_FOUND", {t for t, _, _ in ev_out})

        # 3. Completing 100% Decipherment unlocks Forgotten Language & Ancient Magical Secret bonuses!
        unlocked = advance_language_decipherment(w, civ_aether, s, f"scholars of {s.name}", 90.0, random.Random(4), emit)
        self.assertTrue(unlocked)
        self.assertTrue(civ_aether.language_deciphered)
        self.assertTrue(civ_aether.secret_unlocked)
        self.assertIn(civ_aether.language_name, s.deciphered_languages)
        self.assertIn("mythallar_resonance", s.ancient_secrets)
        self.assertGreaterEqual(get_settlement_ancient_defense_bonus(s), 2.2)
        self.assertGreater(get_settlement_ancient_research_bonus(s), 0.0)
        self.assertIn("LANGUAGE_DECIPHERED", {t for t, _, _ in ev_out})
        self.assertIn("ANCIENT_SECRET_UNLOCKED", {t for t, _, _ in ev_out})

        # Unlock Deep Forge & Wyrm-Speakers secrets too -> military & Wyrm ward bonuses
        advance_language_decipherment(w, w.ancient_civilizations["deep_forge"], s, "smiths", 100.0, random.Random(5), emit)
        advance_language_decipherment(w, w.ancient_civilizations["wyrm_speakers"], s, "seers", 100.0, random.Random(6), emit)
        self.assertGreater(get_faction_ancient_military_bonus(w, s.faction_id), 0.0)
        self.assertGreater(get_settlement_wyrm_ward_bonus(s), 0.0)

        # 4. Premature translation backfire triggers Ancient Curse & Wild Magic Zone
        civ_star = w.ancient_civilizations["star_navigators"]
        wmz_before = len(w.wild_magic_zones)
        weave_before = w.weave_stability
        trigger_premature_translation_backfire(w, civ_star, s, "reckless mage", random.Random(7), emit)
        self.assertEqual(civ_star.backfires_count, 1)
        self.assertLess(w.weave_stability, weave_before)
        self.assertGreater(len(w.wild_magic_zones), wmz_before)
        self.assertIn("ANCIENT_CURSE_BACKFIRE", {t for t, _, _ in ev_out})

        # 5. SQLite persistence + CLI report roundtrip
        res = eng.run()
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "ancients_test.db"
            save_simulation(res, db_path, export_jsonl=False)
            loaded = load_ancient_civilizations(db_path)
            self.assertEqual(len(loaded), 4)
            report = format_ancients_report(db_path)
            self.assertIn("PRE-TIMELINE ANCIENT CIVILIZATIONS", report)

    def test_seasonal_festivals_weddings_coronations_memorial_days_and_traditions(self) -> None:
        import json
        import random
        import sqlite3
        import tempfile
        from pathlib import Path
        from simworld.extractor import format_festivals_report
        from simworld.festivals import (
            celebrate_royal_coronation,
            celebrate_royal_wedding,
            register_memorial_tradition,
            update_festivals_5y,
        )
        from simworld.storage import save_simulation

        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 150
        ev_out: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: ev_out.append((et, imp, sm))

        factions = sorted(w.living_factions(), key=lambda f: f.id)
        fa, fb = factions[0], factions[1]
        cap_a = w.settlements[fa.capital_settlement_id]
        cap_b = w.settlements[fb.capital_settlement_id]
        cap_a.urban_tier = "City"
        cap_a.food = cap_a.population * 2.5
        cap_a.buildings.add("temple")
        cap_a.dominant_faith_id = "LIGHT"
        cap_a.trade_unrest = 25.0

        # 1. Royal Wedding (impact <= 4, calms unrest & boosts house prestige)
        celebrate_royal_wedding(w, fa, fb, emit)
        self.assertLess(cap_a.trade_unrest, 25.0)
        self.assertIn("ROYAL_WEDDING", {t for t, _, _ in ev_out})

        # 2. Royal Coronation (impact <= 4)
        w.year = 165
        ruler_a = w.characters[cap_a.ruler_id]
        celebrate_royal_coronation(w, cap_a, ruler_a, emit)
        self.assertIn("ROYAL_CORONATION", {t for t, _, _ in ev_out})

        # 3. Memorial Day tradition registered from real local tragedy
        mem_label = register_memorial_tradition(w, cap_a, "the Great Dragon Migration")
        self.assertIsNotNone(mem_label)
        assert mem_label is not None
        self.assertIn(mem_label, cap_a.civic_traditions)

        # 4. Periodic 5-year Harvest, Religious & Memorial Day festivals (all low-impact <= 4!)
        w.year = 200
        seen: set[str] = set()
        for try_seed in range(120):
            for st in w.living_settlements():
                st.last_festival_year = 0
                st.food = st.population * 2.5
                st.dominant_faith_id = "LIGHT"
                st.buildings.add("temple")
                st.is_apocalyptic_cult = False
                register_memorial_tradition(w, st, "the Great Siege")
            update_festivals_5y(w, random.Random(try_seed), emit)
            seen = {t for t, _, _ in ev_out}
            if {"HARVEST_FESTIVAL", "RELIGIOUS_FESTIVAL", "MEMORIAL_DAY"} <= seen:
                break
        self.assertTrue({"HARVEST_FESTIVAL", "RELIGIOUS_FESTIVAL", "MEMORIAL_DAY"} <= seen)
        # Every seasonal festival stays strictly low-impact (<= 4) so major chronicles remain clean!
        for _et, imp, _sm in ev_out:
            self.assertLessEqual(imp, 4)

        # 5. SQLite persistence + CLI report roundtrip
        res = eng.run()
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "festivals_test.db"
            save_simulation(res, db_path, export_jsonl=False)
            conn = sqlite3.connect(db_path)
            row = conn.execute(
                "SELECT civic_traditions_json FROM settlements WHERE id = ?", (cap_a.id,)
            ).fetchone()
            conn.close()
            self.assertIsNotNone(row)
            assert row is not None
            self.assertGreaterEqual(len(json.loads(row[0])), 1)
            report = format_festivals_report(db_path, limit=10)
            self.assertIn("SEASONAL EVENTS, FESTIVALS & CIVIC TRADITIONS", report)

    def test_true_cultural_identity_divergence_hybridization_coupling_and_funerals(self) -> None:
        import random
        import tempfile
        from pathlib import Path
        from simworld.cultures import (
            celebrate_royal_funeral,
            create_culture_for_settlement,
            get_culture_diplomacy_offset,
            get_settlement_culture_modifiers,
            update_cultures_5y,
        )
        from simworld.extractor import format_cultures_report
        from simworld.models import Biome
        from simworld.storage import load_cultures, save_simulation

        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 200
        ev_out: list[tuple[str, int, str]] = []
        emit = lambda et, imp, sm, _a=None, _s=None: ev_out.append((et, imp, sm))

        towns = sorted(w.living_settlements(), key=lambda s: s.id)
        s1, s2 = towns[0], towns[1]

        # 1. Two Human realms in different biomes develop genuinely distinct independent 8-pillar cultures!
        s1.race = "Human"
        s1.biome = Biome.COASTAL
        s2.race = "Human"
        s2.biome = Biome.VOLCANIC
        c1 = create_culture_for_settlement(w, s1, random.Random(10))
        c2 = create_culture_for_settlement(w, s2, random.Random(20))
        self.assertNotEqual(c1.id, c2.id)
        self.assertNotEqual(c1.name, c2.name)
        self.assertNotEqual(c1.architecture_style, c2.architecture_style)
        self.assertNotEqual(c1.funeral_tradition, c2.funeral_tradition)
        self.assertTrue(len(c1.social_values) == 3 and len(c1.cultural_traditions) >= 2)

        # 2. Diplomacy affinity (+12 same culture) vs Social Value clash (< 0)
        s2.culture_id = c1.id
        self.assertEqual(get_culture_diplomacy_offset(w, s1.faction_id, s2.faction_id), 12.0)
        s2.culture_id = c2.id
        c1.language_family = "Commonic"
        c2.language_family = "Draconic"
        c1.social_values = ["Egalitarian", "Mercantile", "Hospitality"]
        c2.social_values = ["Hierarchical", "Martial", "Stoic"]
        self.assertLess(get_culture_diplomacy_offset(w, s1.faction_id, s2.faction_id), 0.0)

        # 3. Mechanical modifiers from Legal System & Social Values
        c1.legal_system = "Arcane Compact"
        c1.social_values = ["Scholarly", "Egalitarian", "Hospitality"]
        mods = get_settlement_culture_modifiers(w, s1)
        self.assertGreaterEqual(mods["research_bonus"], 0.22)
        c2.legal_system = "Oath-Duel Custom"
        self.assertGreaterEqual(get_settlement_culture_modifiers(w, s2)["military_bonus"], 0.20)

        # 4. Sustained multi-race migration & diaspora -> Cultural Hybridization (Creole language & Syncretic Culture!)
        s1.diaspora = {"Elf": 220}
        s1.cultural_diversity = 0.52
        s1.hybrid_exposure_years = 440
        hybridized = False
        for try_seed in range(50):
            s1.culture_id = c1.id
            s1.hybrid_exposure_years = 440
            update_cultures_5y(w, random.Random(try_seed), emit)
            if s1.culture_id != c1.id and w.cultures[s1.culture_id].is_hybrid:
                hybridized = True
                break
        self.assertTrue(hybridized)
        hyb = w.cultures[s1.culture_id]
        self.assertIn("Creole", hyb.native_language)
        self.assertIn(c1.id, hyb.parent_culture_ids)
        self.assertIn("CULTURE_HYBRIDIZED", {t for t, _, _ in ev_out})

        # 5. Cultural Divergence when shared-culture city drifts across centuries
        s1.diaspora.clear()
        s1.cultural_diversity = 0.0
        s1.culture_id = c2.id
        s2.culture_id = c2.id
        diverged = False
        for try_seed in range(60):
            s2.culture_id = c2.id
            s2.cultural_drift_years = 320
            update_cultures_5y(w, random.Random(try_seed), emit)
            if s2.culture_id != c2.id:
                diverged = True
                break
        self.assertTrue(diverged)
        self.assertIn("CULTURE_DIVERGED", {t for t, _, _ in ev_out})

        # 6. Royal Funeral using the city's Funeral Tradition
        s1.urban_tier = "City"
        s1.last_festival_year = 0
        ruler = w.characters[s1.ruler_id]
        celebrate_royal_funeral(w, s1, ruler, emit)
        self.assertIn("ROYAL_FUNERAL", {t for t, _, _ in ev_out})

        # 7. SQLite persistence + CLI report roundtrip
        res = eng.run()
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "cultures_test.db"
            save_simulation(res, db_path, export_jsonl=False)
            loaded = load_cultures(db_path)
            self.assertGreaterEqual(len(loaded), 4)
            report = format_cultures_report(db_path, limit=10)
            self.assertIn("TRUE CULTURAL IDENTITIES", report)

    def test_historical_causality_domino_chains_tracer_persistence_and_report(self) -> None:
        import json
        import tempfile
        from pathlib import Path
        from simworld.extractor import (
            extract_causal_chains,
            format_causes_report,
            format_chronicle,
            trace_event_causality,
        )
        from simworld.storage import export_web_json, load_events, save_simulation

        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        s1 = w.living_settlements()[0]
        s2 = w.living_settlements()[1]

        # Simulate the exact 7-step historical consequence domino chain!
        w.year = 300
        e1 = eng._emit("WAR_DECLARED", 8, "Two kingdoms began fighting over territorial claims.", [], s1.id)
        w.year = 301
        e2 = eng._emit("TRADE_ROUTE_DISRUPTED", 7, "Merchant caravans stopped crossing the disputed border.", [], s1.id)
        w.year = 302
        e3 = eng._emit("TRADE_SUPPLY_SHOCK", 7, "Iron and food shortages struck nearby settlements.", [], s1.id)
        w.year = 303
        e4 = eng._emit("REFUGEE_EXODUS", 7, "Refugees fled economic hardship toward neighboring cities.", [], s2.id)
        w.year = 304
        e5 = eng._emit("GUILD_LEVERAGE", 8, "The Merchant Guild offered escort protection for political concessions.", [], s1.id)
        w.year = 305
        e6 = eng._emit("QUEST_POSTED", 6, "Quest posted to clear raiders and reopen the trade lane.", [], s1.id)
        w.year = 306
        e7 = eng._emit("QUEST_COMPLETED", 7, "An adventuring party cleared the threat along the road.", [], s1.id)
        w.year = 306
        e8 = eng._emit("TRADE_ROUTE_RESTORED", 7, "Trade reopened as the Merchant Guild cemented regional power.", [], s1.id)

        # Verify causal pointers & shared root across all 8 steps!
        self.assertIsNone(e1.cause_event_id)
        self.assertEqual(e2.cause_event_id, e1.id)
        self.assertEqual(e3.cause_event_id, e2.id)
        self.assertEqual(e4.cause_event_id, e3.id)
        self.assertEqual(e5.cause_event_id, e3.id)
        self.assertEqual(e6.cause_event_id, e3.id)
        self.assertEqual(e7.cause_event_id, e6.id)
        self.assertEqual(e8.cause_event_id, e7.id)
        for ev in (e2, e3, e4, e5, e6, e7, e8):
            self.assertEqual(ev.root_event_id, e1.id)
            self.assertIsNotNone(ev.cause_relation)

        res = eng.run()
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "causality_test.db"
            jsonl_path = Path(td) / "causality_events.jsonl"
            web_path = Path(td) / "causality_web.json"
            save_simulation(res, db_path, export_jsonl=True, jsonl_path=jsonl_path)
            export_web_json(res, web_path)

            # 1. SQLite load_events preserves id, cause_event_id, root_event_id, cause_relation
            rows = load_events(db_path, min_impact=1, limit=None)
            row_e8 = next(r for r in rows if r["id"] == e8.id)
            self.assertEqual(row_e8["cause_event_id"], e7.id)
            self.assertEqual(row_e8["root_event_id"], e1.id)
            self.assertEqual(row_e8["cause_relation"], "REOPENED_BY")

            # 2. JSONL and Web JSON carry causal metadata
            jsonl_lines = [json.loads(ln) for ln in jsonl_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            self.assertTrue(any(j.get("cause_event_id") == e7.id for j in jsonl_lines))
            web_data = json.loads(web_path.read_text(encoding="utf-8"))
            self.assertTrue(any(ev.get("causeEventId") == e7.id for ev in web_data["events"]))

            # 3. Story Extractor: Top Domino Chains & Single-Event "Why It Happened" Tracer
            chains = extract_causal_chains(db_path, top_n=5)
            self.assertGreaterEqual(len(chains), 1)
            top_chain = next(c for c in chains if c["root_id"] == e1.id)
            self.assertGreaterEqual(top_chain["depth"], 5)
            self.assertGreaterEqual(len(top_chain["subsystems"]), 3)

            trace = trace_event_causality(db_path, e8.id)
            self.assertIsNotNone(trace)
            assert trace is not None
            anc_ids = [int(a["id"]) for a in trace["ancestors"]]
            self.assertEqual(anc_ids[0], e1.id)
            self.assertEqual(anc_ids[-1], e8.id)

            # 4. Reports render cleanly
            report_top = format_causes_report(db_path, top_n=3)
            self.assertIn("HISTORICAL CAUSALITY & DOMINO CHAINS", report_top)
            report_ev = format_causes_report(db_path, event_id=e8.id)
            self.assertIn(f"CAUSAL EXPLANATION FOR EVENT #{e8.id}", report_ev)
            chron = format_chronicle(db_path, min_impact=7, limit=50)
            self.assertIn(f"<- #{e7.id}", chron)

    def test_sqlite_and_web_json_full_parity(self) -> None:
        import json
        import sqlite3
        import tempfile
        from pathlib import Path
        from simworld.storage import (
            export_web_json,
            load_adventuring_parties,
            load_ancient_civilizations,
            load_artifacts,
            load_cultures,
            load_dungeons,
            load_events,
            load_guilds,
            load_migration_waves,
            load_noble_houses,
            load_pantheon,
            load_quests,
            load_run_meta,
            load_trade_routes,
            save_simulation,
        )

        res = SimulationEngine(SimulationConfig(seed=42, years=350)).run()
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "parity.db"
            web_path = Path(td) / "parity_web.json"
            save_simulation(res, db_path, export_jsonl=False)
            export_web_json(res, web_path)

            web = json.loads(web_path.read_text(encoding="utf-8"))
            meta = load_run_meta(db_path)

            # 1. Dedicated relational tables exist and match world state
            self.assertEqual(len(load_quests(db_path)), len(res.world.quests))
            self.assertEqual(len(load_adventuring_parties(db_path)), len(res.world.adventuring_parties))
            self.assertEqual(len(load_artifacts(db_path)), len(web["metadata"]["artifacts"]))
            self.assertEqual(len(load_pantheon(db_path)), len(web["metadata"]["pantheon"]))
            self.assertEqual(len(load_guilds(db_path)), len(web["metadata"]["guilds"]))
            self.assertEqual(len(load_ancient_civilizations(db_path)), len(web["metadata"]["ancientCivilizations"]))
            self.assertEqual(len(load_cultures(db_path)), len(web["metadata"]["cultures"]))
            self.assertEqual(len(load_trade_routes(db_path)), len(res.world.trade_routes))
            self.assertEqual(len(load_dungeons(db_path)), len(res.world.dungeons))
            self.assertEqual(len(load_migration_waves(db_path)), len(res.world.migration_waves))
            self.assertGreaterEqual(len(load_noble_houses(db_path)), len(web["metadata"]["nobleHouses"]))

            # 2. run_meta carries dynamic_ages and ley_nexuses matching web metadata
            self.assertEqual(meta["dynamic_ages"], web["metadata"]["ages"])
            self.assertEqual(meta["ley_nexuses"], web["metadata"]["leyNexuses"])

            # 3. Extended snapshots & settlement_snapshots match web JSON 1-to-1
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            try:
                dmz_rows = conn.execute("SELECT * FROM dead_magic_zones ORDER BY id ASC").fetchall()
                self.assertEqual(len(dmz_rows), len(web["metadata"]["deadMagicZones"]))

                snap_rows = conn.execute("SELECT * FROM snapshots ORDER BY year ASC").fetchall()
                self.assertEqual(len(snap_rows), len(web["snapshots"]))
                last_db_snap = snap_rows[-1]
                last_web_snap = web["snapshots"][-1]
                self.assertEqual(last_db_snap["year"], last_web_snap["year"])
                self.assertAlmostEqual(last_db_snap["weave_stability"], last_web_snap["weaveStability"], places=1)
                self.assertEqual(bool(last_db_snap["spellplague_active"]), last_web_snap["spellplagueActive"])
                self.assertEqual(json.loads(last_db_snap["active_parties_json"]), last_web_snap["activeParties"])
                self.assertEqual(json.loads(last_db_snap["active_quests_json"]), last_web_snap["activeQuests"])
                self.assertEqual(json.loads(last_db_snap["active_trade_routes_json"]), last_web_snap["activeTradeRoutes"])
                self.assertEqual(json.loads(last_db_snap["living_dungeons_json"]), last_web_snap["livingDungeons"])
                self.assertEqual(json.loads(last_db_snap["active_migrations_json"]), last_web_snap["activeMigrations"])

                ss_rows = conn.execute(
                    "SELECT * FROM settlement_snapshots WHERE year = ? ORDER BY settlement_id ASC",
                    (last_web_snap["year"],),
                ).fetchall()
                self.assertEqual(len(ss_rows), len(last_web_snap["settlements"]))
                web_s_by_id = {s["id"]: s for s in last_web_snap["settlements"]}
                for r in ss_rows:
                    ws = web_s_by_id[r["settlement_id"]]
                    ex = json.loads(r["extra_json"])
                    self.assertEqual(r["urban_tier"], ws["urbanTier"])
                    self.assertEqual(r["dominant_faith_id"], ws["dominantFaithId"])
                    self.assertAlmostEqual(r["arcane_level"], ws["arcaneLevel"], places=2)
                    self.assertEqual(r["culture_id"], ws["cultureId"])
                    self.assertEqual(r["culture_name"], ws["cultureName"])
                    self.assertEqual(ex.get("buildings", []), ws["buildings"])
                    self.assertEqual(ex.get("guilds", []), ws["guilds"])
                    self.assertEqual(ex.get("diaspora", {}), ws["diaspora"])
                    self.assertEqual(ex.get("ancientSecrets", []), ws["ancientSecrets"])
                    self.assertEqual(ex.get("civicTraditions", []), ws["civicTraditions"])
            finally:
                conn.close()

            # 4. Events causality columns match web JSON 1-to-1
            db_events = load_events(db_path, min_impact=1, limit=None)
            self.assertEqual(len(db_events), len(web["events"]))
            for de, we in zip(db_events, web["events"]):
                self.assertEqual(de["id"], we["id"])
                self.assertEqual(de["cause_event_id"], we.get("causeEventId"))
                self.assertEqual(de["root_event_id"], we.get("rootEventId"))
                self.assertEqual(de["cause_relation"], we.get("causeRelation"))


if __name__ == "__main__":
    unittest.main()
