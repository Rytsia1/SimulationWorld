"""Phase 8 — Political & Economic Generation tests (Steps 8.1 through 8.6 + Persistence/SQLite/Web JSON/CLI)."""

from __future__ import annotations

from io import StringIO
import json
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

from simworld.cli import main as cli_main
from simworld.config import SimulationConfig
from simworld.engine import SimulationEngine
from simworld.models import Biome, FactionTier, TradeRoute
from simworld.persistence import deserialize_engine_state, serialize_engine_state
from simworld.politics import (
    GovernmentForm,
    InstitutionCategory,
    LawCode,
    MilitaryDoctrine,
    PoliticalProfile,
    PoliticalValidator,
    build_or_sync_faction_politics,
    generate_economic_profile,
    generate_law_code,
    generate_military_doctrine,
    generate_political_institutions,
    get_faction_political_warfare_bonus,
    is_elective_succession,
    select_government_form,
)
from simworld.storage import (
    export_web_json,
    load_political_institutions,
    load_political_profiles,
    load_political_validations,
    save_simulation,
)
from simworld.worldgen import spawn_character


class TestPhase8PoliticsAndEconomy(unittest.TestCase):
    def test_step_8_1_and_8_2_six_governments_and_six_law_domains(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        fac = w.living_factions()[0]
        cap = w.settlements[fac.capital_settlement_id]

        # 1. Merchant Republic
        fac.tier = FactionTier.MERCHANT_REPUBLIC
        gf, _, _, _ = select_government_form(w, fac, [cap])
        self.assertEqual(gf, GovernmentForm.MERCHANT_REPUBLIC)
        law_mr = generate_law_code(w, fac, gf, [cap])
        self.assertEqual(law_mr.inheritance, "Merchant Share-Succession")
        self.assertEqual(law_mr.taxation, "Maritime Customs & Tariffs")

        # 2. Tribal Confederation
        fac.tier = FactionTier.TRIBAL_CONFEDERATION
        gf, _, _, cent = select_government_form(w, fac, [cap])
        self.assertEqual(gf, GovernmentForm.TRIBAL_CONFEDERATION)
        self.assertLessEqual(cent, 0.45)
        law_tr = generate_law_code(w, fac, gf, [cap])
        self.assertEqual(law_tr.property_law, "Communal Clan-Land")
        self.assertEqual(law_tr.crime, "Blood-Price & Wergild")

        # 3. Theocracy
        fac.tier = FactionTier.KINGDOM
        fac.government_type = "Theocratic Kingdom"
        gf, _, _, _ = select_government_form(w, fac, [cap])
        self.assertEqual(gf, GovernmentForm.THEOCRACY)
        law_th = generate_law_code(w, fac, gf, [cap])
        self.assertEqual(law_th.citizenship, "Faithful-Only Covenant")

        # 4. Oligarchy
        fac.government_type = "Magocratic Conclave"
        gf, _, _, _ = select_government_form(w, fac, [cap])
        self.assertEqual(gf, GovernmentForm.OLIGARCHY)

        # 5. Republic (City-State with Free Civic Assembly & Common Charter Law)
        fac.tier = FactionTier.CITY_STATE
        fac.government_type = "Free Civic Assembly"
        if cap.culture_id and cap.culture_id in w.cultures:
            w.cultures[cap.culture_id].legal_system = "Common Charter Law"
        cap.has_academy = False
        gf, _, _, _ = select_government_form(w, fac, [cap])
        self.assertEqual(gf, GovernmentForm.REPUBLIC)
        build_or_sync_faction_politics(w, fac, [cap])
        self.assertTrue(is_elective_succession(w, fac.id))

        # Verify elective succession selects highest-skill candidate over oldest
        old_ruler = w.characters[cap.ruler_id]  # type: ignore[index]
        c_old = spawn_character(w, house=old_ruler.house, subrace_id=old_ruler.subrace_id, age=42, parent_id=None, settlement_id=cap.id, role="HEIR", rng=random.Random(1))
        c_smart = spawn_character(w, house=old_ruler.house, subrace_id=old_ruler.subrace_id, age=24, parent_id=None, settlement_id=cap.id, role="HEIR", rng=random.Random(2))
        c_old.skills = {k: 30 for k in c_old.skills}
        c_smart.skills = {k: 95 for k in c_smart.skills}
        eng._register_character(c_old)
        eng._register_character(c_smart)
        eng._kill_character(old_ruler, "old age")
        eng._resolve_succession(cap, old_ruler)
        self.assertEqual(cap.ruler_id, c_smart.id)

        # 6. Monarchy
        fac.tier = FactionTier.EMPIRE
        fac.government_type = "Imperial Autocracy"
        if cap.culture_id and cap.culture_id in w.cultures:
            w.cultures[cap.culture_id].legal_system = "Imperial Edict"
        cap.is_apocalyptic_cult = False
        cap.faith_devotion = 0.50
        cap.has_academy = False
        gf, _, _, _ = select_government_form(w, fac, [cap])
        self.assertEqual(gf, GovernmentForm.MONARCHY)

    def test_step_8_3_military_structure_six_pillars_and_warfare_hooks(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        fac = w.living_factions()[0]
        cap = w.settlements[fac.capital_settlement_id]

        # Coastal settlement -> nonzero naval_forces & normalized shares summing to 1.0
        cap.biome = Biome.COASTAL
        cap.buildings.add("harbor")
        cap.has_academy = True
        fac.domesticated_fauna.add("griffon_cavalry")
        law = generate_law_code(w, fac, GovernmentForm.MERCHANT_REPUBLIC, [cap])
        mil_coast = generate_military_doctrine(w, fac, GovernmentForm.MERCHANT_REPUBLIC, law, [cap])
        self.assertGreater(mil_coast.naval_forces, 0.0)
        self.assertIn("Griffon Sky-Lancers", mil_coast.specialized_units)
        self.assertIn("Arcane Battle-Mages", mil_coast.specialized_units)
        self.assertIn("Ironclad Marines", mil_coast.specialized_units)
        total_sh = (
            mil_coast.professional_army
            + mil_coast.feudal_levies
            + mil_coast.mercenary_forces
            + mil_coast.militia
            + mil_coast.naval_forces
            + mil_coast.specialized_units_share
        )
        self.assertAlmostEqual(total_sh, 1.0, places=2)

        # Landlocked settlement -> strictly 0.0 naval_forces
        inland_s = next(s for s in w.living_settlements() if s.biome != Biome.COASTAL)
        inland_s.buildings.discard("harbor")
        inland_tile = next(
            (t for t in w.world_map.tiles if t.biome == Biome.VOLCANIC and not t.is_delta),  # type: ignore[union-attr]
            None,
        )
        if inland_tile is not None:
            inland_s.x, inland_s.y = float(inland_tile.x), float(inland_tile.y)
            inland_s.biome = Biome.VOLCANIC
        inland_fac = w.factions[inland_s.faction_id]
        mil_land = generate_military_doctrine(w, inland_fac, GovernmentForm.MONARCHY, law, [inland_s])
        self.assertEqual(mil_land.naval_forces, 0.0)

        build_or_sync_faction_politics(w, fac, [cap])
        self.assertGreater(get_faction_political_warfare_bonus(w, fac.id), 0.0)

    def test_step_8_4_economic_identity_five_drivers(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        sts = sorted(w.living_settlements(), key=lambda st: st.id)
        s1, s2 = sts[0], sts[1]
        fac = w.factions[s1.faction_id]

        eco_before = generate_economic_profile(w, fac, [s1])
        s1.population = 4500
        s1.urban_tier = "City"
        s1.buildings.update({"market", "harbor", "academy"})
        tid = w.allocate_trade_route_id()
        w.trade_routes[tid] = TradeRoute(
            id=tid,
            exporter_settlement_id=s1.id,
            importer_settlement_id=s2.id,
            commodity="iron",
            commodity_label="Deep Steel",
            route_mode="SEA",
            established_year=1,
            status="ACTIVE",
        )
        eco_after = generate_economic_profile(w, fac, [s1])
        self.assertGreater(eco_after.infrastructure_score, eco_before.infrastructure_score)
        self.assertGreater(eco_after.trade_connections_count, eco_before.trade_connections_count)
        self.assertGreater(eco_after.fiscal_capacity, eco_before.fiscal_capacity)
        self.assertIn("Deep Steel", eco_after.key_exports)

    def test_step_8_5_political_institutions_all_six_categories(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        fac = w.living_factions()[0]
        cap = w.settlements[fac.capital_settlement_id]
        cap.buildings.update({"market", "temple", "barracks"})

        insts = generate_political_institutions(w, fac, GovernmentForm.MONARCHY, [cap])
        cats = {i.category for i in insts}
        for expected in (
            InstitutionCategory.NOBLE_HOUSES,
            InstitutionCategory.COUNCILS,
            InstitutionCategory.GUILDS,
            InstitutionCategory.BUREAUCRACY,
            InstitutionCategory.RELIGIOUS_AUTHORITIES,
            InstitutionCategory.MILITARY_ORDERS,
        ):
            self.assertIn(expected, cats)
        for ins in insts:
            self.assertGreaterEqual(ins.influence, 0.0)
            self.assertLessEqual(ins.influence, 100.0)
            self.assertGreaterEqual(ins.loyalty, 0.0)
            self.assertLessEqual(ins.loyalty, 100.0)

    def test_step_8_6_political_validator_and_deterministic_realignment(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world

        # Fresh world validates cleanly with 0 errors
        report = PoliticalValidator.validate_world_politics(w)
        self.assertTrue(report.valid, f"Fresh world political validation failed: {report.issues}")

        # Test synthetic incoherence detection
        fac = w.living_factions()[0]
        cap = w.settlements[fac.capital_settlement_id]
        bad_prof = PoliticalProfile(
            faction_id=fac.id,
            government_form=GovernmentForm.MERCHANT_REPUBLIC,
            executive_title="Grand Doge",
            legislative_body="Grand Merchant Senate",
            centralization=0.5,
            law_code=LawCode(
                inheritance="Hereditary Primogeniture",
                property_law="Crown Feudal Tenure",
                taxation="Agrarian Hearth-Tithe",
                crime="Royal Writ & Trial",
                military_obligation="Feudal Vassal Levy",
                citizenship="Hereditary Subjecthood",
            ),
            military=MilitaryDoctrine(naval_forces=0.35),
            economy=generate_economic_profile(w, fac, [cap]),
            institutions=[],
        )
        errs = PoliticalValidator.validate_profile(w, fac, bad_prof, [cap])
        codes = {e.code for e in errs}
        self.assertIn("MERCHANT_REPUBLIC_FEUDAL_LAW", codes)
        self.assertIn("MERCHANT_REPUBLIC_NO_GUILDS", codes)
        self.assertIn("INSUFFICIENT_INSTITUTIONS", codes)

        # Deterministic realignment restores full validity
        realigned = build_or_sync_faction_politics(w, fac, [cap])
        self.assertTrue(realigned.valid)
        self.assertEqual(PoliticalValidator.validate_profile(w, fac, realigned, [cap]), [])

    def test_checkpoint_sqlite_web_json_and_cli_politics(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=30, snapshot_interval=10))
        eng.initialize()
        for _ in range(15):
            eng.step_year()

        # Lossless checkpoint preserves PoliticalProfile on factions
        blob = serialize_engine_state(eng.export_state())
        restored = SimulationEngine.from_state(deserialize_engine_state(blob))
        f_orig = eng.world.living_factions()[0]
        f_rest = restored.world.factions[f_orig.id]
        self.assertIsInstance(f_rest.political_profile, PoliticalProfile)
        self.assertEqual(
            f_orig.political_profile.to_dict(),  # type: ignore[union-attr]
            f_rest.political_profile.to_dict(),  # type: ignore[union-attr]
        )

        for _ in range(15):
            eng.step_year()
            restored.step_year()
        r1 = eng.finalize()
        r2 = restored.finalize()
        self.assertEqual(r1.stats["final_population"], r2.stats["final_population"])
        self.assertEqual(len(r1.events), len(r2.events))

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "phase8_pol.db"
            web_path = Path(tmp) / "phase8_web.json"
            save_simulation(r1, db_path, export_jsonl=False)
            export_web_json(r1, web_path)

            profiles = load_political_profiles(db_path)
            self.assertGreater(len(profiles), 0)
            self.assertIn("inheritance", profiles[0]["law_code"])
            insts = load_political_institutions(db_path)
            self.assertGreater(len(insts), 0)
            vals = load_political_validations(db_path)
            self.assertEqual([v for v in vals if v["severity"] == "ERROR"], [])

            web_data = json.loads(web_path.read_text(encoding="utf-8"))
            self.assertIn("politics", web_data["metadata"])
            self.assertTrue(web_data["metadata"]["politics"]["validationValid"])

            buf = StringIO()
            with patch("sys.stdout", buf):
                rc = cli_main(["politics", str(db_path)])
            self.assertEqual(rc, 0)
            out_txt = buf.getvalue()
            self.assertIn("=== POLITICAL & ECONOMIC PROFILES", out_txt)
            self.assertIn("Validation: VALID", out_txt)


if __name__ == "__main__":
    unittest.main()
