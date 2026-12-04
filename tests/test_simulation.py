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
        # Strict requirement: under 60 seconds (expected ~3-8s)
        self.assertLess(res.elapsed_seconds, 30.0)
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


if __name__ == "__main__":
    unittest.main()
