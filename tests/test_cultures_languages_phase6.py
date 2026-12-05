"""Phase 6 — Culture & Language Generation tests (Steps 6.1 through 6.6 + Persistence/SQLite/Web JSON/CLI)."""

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
from simworld.cultures import (
    compute_divergence_pressures,
    create_culture_for_settlement,
    get_culture_diplomacy_offset,
    get_settlement_culture_modifiers,
    update_cultures_5y,
)
from simworld.engine import SimulationEngine
from simworld.languages import (
    CORE_CONCEPTS,
    LANGUAGE_FAMILIES,
    Language,
    compute_mutual_intelligibility,
    create_creole_language,
    create_language_for_culture,
    evolve_language_step,
    format_full_character_title,
    generate_character_name,
    generate_house_name,
    generate_settlement_name,
    generate_word,
)
from simworld.models import Biome, DiplomacyStatus, TradeRoute
from simworld.persistence import deserialize_engine_state, serialize_engine_state
from simworld.storage import (
    export_web_json,
    load_cultures,
    load_languages,
    save_simulation,
)
from simworld.worldgen import spawn_character


class TestPhase6CultureAndLanguage(unittest.TestCase):
    def test_step_6_1_expanded_eleven_culture_attributes_and_modifiers(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        self.assertGreater(len(w.cultures), 0)
        self.assertGreater(len(w.languages), 0)

        # Every Year-0 culture must carry all 11 anthropological pillars & a valid living Language link
        for cul in w.cultures.values():
            self.assertEqual(len(cul.social_values), 3)
            self.assertTrue(bool(cul.family_structure))
            self.assertTrue(bool(cul.marriage_custom))
            self.assertTrue(bool(cul.funeral_tradition))
            self.assertTrue(bool(cul.clothing_style))
            self.assertTrue(bool(cul.cuisine_style))
            self.assertTrue(bool(cul.art_style))
            self.assertTrue(bool(cul.music_style))
            self.assertTrue(bool(cul.architecture_style))
            self.assertTrue(bool(cul.social_hierarchy))
            self.assertTrue(bool(cul.legal_system))
            self.assertIsNotNone(cul.language_id)
            self.assertIn(cul.language_id, w.languages)

        # Two Human settlements in distinct biomes produce genuinely different material culture & customs
        towns = sorted(w.living_settlements(), key=lambda st: st.id)
        s1, s2 = towns[0], towns[1]
        s1.race, s1.biome = "Human", Biome.COASTAL
        s2.race, s2.biome = "Human", Biome.TUNDRA
        c1 = create_culture_for_settlement(w, s1, random.Random(11))
        c2 = create_culture_for_settlement(w, s2, random.Random(22))
        self.assertNotEqual(c1.clothing_style, c2.clothing_style)
        self.assertNotEqual(c1.cuisine_style, c2.cuisine_style)
        self.assertNotEqual(c1.art_style, c2.art_style)
        self.assertNotEqual(c1.music_style, c2.music_style)

        # Lightweight O(1) modifiers from social_hierarchy & family_structure
        c1.social_hierarchy = "Warrior-Oath Band"
        c1.family_structure = "Extended Clan-Kin"
        mods = get_settlement_culture_modifiers(w, s1)
        self.assertGreaterEqual(mods["military_bonus"], 0.05)
        self.assertGreaterEqual(mods["marriage_prestige"], 4.0)

    def test_step_6_2_and_6_3_language_families_and_naming_generator(self) -> None:
        self.assertGreaterEqual(len(LANGUAGE_FAMILIES), 9)
        for fam_name, spec in LANGUAGE_FAMILIES.items():
            self.assertGreaterEqual(len(spec.phonology.consonants), 8, fam_name)
            self.assertGreaterEqual(len(spec.phonology.vowels), 4, fam_name)
            self.assertGreaterEqual(len(spec.phonology.syllable_structures), 3, fam_name)
            self.assertEqual(set(spec.proto_lexicon.keys()), set(CORE_CONCEPTS), fam_name)

        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        elvish = create_language_for_culture(w, "Elvish", "High Sylvan", random.Random(5))
        dwarvic = create_language_for_culture(w, "Dwarvic", "Khazad-Deep", random.Random(5))

        # Deterministic, pronounceable, culturally distinct names
        elf_n1 = generate_character_name(elvish, random.Random(99))
        elf_n2 = generate_character_name(elvish, random.Random(99))
        dw_n = generate_character_name(dwarvic, random.Random(99))
        self.assertEqual(elf_n1, elf_n2)
        self.assertNotEqual(elf_n1, dw_n)

        h_elf = generate_house_name(elvish, random.Random(12), set())
        p_dw = generate_settlement_name(dwarvic, random.Random(12), specialization="METALLURGY", existing=set())
        self.assertGreaterEqual(len(h_elf), 4)
        self.assertGreaterEqual(len(p_dw), 4)

        title = format_full_character_title(dw_n, h_elf, dwarvic, p_dw)
        self.assertIn("Clan", title)

        # Hybrid cultural naming in spawn_character uses settlement's living Language
        s1 = w.settlements[1]
        c_lang = w.cultures[s1.culture_id].language_id  # type: ignore[index]
        self.assertIsNotNone(c_lang)
        new_char = spawn_character(
            w,
            house="",
            subrace_id=s1.subrace_id,
            age=25,
            parent_id=None,
            settlement_id=s1.id,
            role="RULER",
            rng=random.Random(77),
        )
        self.assertTrue(bool(new_char.name) and bool(new_char.house))

    def test_step_6_4_cultural_divergence_all_six_drivers(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        towns = sorted(w.living_settlements(), key=lambda st: st.id)
        s1, s2 = towns[0], towns[1]
        base_cul = w.cultures[s1.culture_id]  # type: ignore[index]
        s2.culture_id = base_cul.id

        # Configure all 6 divergence pressures between s1 and s2
        s2.x = s1.x + 25.0
        s2.biome = Biome.VOLCANIC if s1.biome != Biome.VOLCANIC else Biome.TUNDRA
        s2.faction_id = s1.faction_id + 1 if (s1.faction_id + 1) in w.factions else s2.faction_id
        s2.cultural_diversity = 0.35
        s2.dominant_faith_id = "DEATH" if s1.dominant_faith_id != "DEATH" else "LIGHT"
        key = (min(s1.faction_id, s2.faction_id), max(s1.faction_id, s2.faction_id))
        from simworld.diplomacy import get_or_create_relation

        rel = get_or_create_relation(w, s1.faction_id, s2.faction_id)
        rel.status = DiplomacyStatus.AT_WAR
        # Add cross-cultural trade route to a 3rd city with a distinct culture
        s3 = towns[2]
        self.assertNotEqual(s3.culture_id, base_cul.id)
        tid = w.allocate_trade_route_id()
        w.trade_routes[tid] = TradeRoute(
            id=tid,
            exporter_settlement_id=s2.id,
            importer_settlement_id=s3.id,
            commodity="iron",
            commodity_label="Iron",
            route_mode="LAND",
            established_year=1,
            status="ACTIVE",
        )

        pressures = compute_divergence_pressures(w, s2, base_cul, [s1, s2])
        self.assertGreater(pressures["Geographic Isolation"], 0.0)
        self.assertGreater(pressures["Political Separation"], 0.0)
        self.assertGreater(pressures["Migration"], 0.0)
        self.assertGreater(pressures["Religious Differences"], 0.0)
        self.assertGreater(pressures["War"], 0.0)
        self.assertGreater(pressures["Trade"], 0.0)

        # Trigger divergence -> records divergence_cause & branches a daughter Language
        w.year = 200
        s1.diaspora.clear()
        s2.diaspora.clear()
        s1.hybrid_exposure_years = 0
        s2.hybrid_exposure_years = 0
        diverged = False
        for try_seed in range(60):
            s2.culture_id = base_cul.id
            s2.cultural_drift_years = 310
            update_cultures_5y(w, random.Random(try_seed), eng._emit)
            if s2.culture_id != base_cul.id and not w.cultures[s2.culture_id].is_hybrid:
                diverged = True
                break
        self.assertTrue(diverged)
        new_cul = w.cultures[s2.culture_id]  # type: ignore[index]
        self.assertIsNotNone(new_cul.divergence_cause)
        self.assertIn(base_cul.id, new_cul.parent_culture_ids)
        self.assertIsNotNone(new_cul.language_id)
        new_lang = w.languages[new_cul.language_id]  # type: ignore[index]
        assert isinstance(new_lang, Language)
        self.assertEqual(new_lang.parent_language_id, base_cul.language_id)

    def test_step_6_5_multi_channel_cultural_hybridization_and_creole(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        towns = sorted(w.living_settlements(), key=lambda st: st.id)
        s1, s2 = towns[0], towns[1]

        # Same-race cross-cultural Trade hybridization (no multi-race diaspora needed!)
        s1.race, s2.race = "Human", "Human"
        s1.diaspora.clear()
        s1.cultural_diversity = 0.0
        c1 = create_culture_for_settlement(w, s1, random.Random(101))
        c2 = create_culture_for_settlement(w, s2, random.Random(202))
        tid = w.allocate_trade_route_id()
        w.trade_routes[tid] = TradeRoute(
            id=tid,
            exporter_settlement_id=s1.id,
            importer_settlement_id=s2.id,
            commodity="grain",
            commodity_label="Grain",
            route_mode="LAND",
            established_year=1,
            status="ACTIVE",
        )
        w.year = 250
        hybridized = False
        for try_seed in range(60):
            s1.culture_id = c1.id
            s1.hybrid_exposure_years = 440
            update_cultures_5y(w, random.Random(try_seed), eng._emit)
            if s1.culture_id != c1.id and w.cultures[s1.culture_id].is_hybrid:
                hybridized = True
                break
        self.assertTrue(hybridized, "Expected sustained cross-cultural trade to produce a hybrid culture")
        hyb = w.cultures[s1.culture_id]  # type: ignore[index]
        self.assertTrue(hyb.is_hybrid)
        self.assertIn("Creole", hyb.native_language)
        self.assertIn(c1.id, hyb.parent_culture_ids)
        self.assertIn(c2.id, hyb.parent_culture_ids)
        creole_lang = w.languages[hyb.language_id]  # type: ignore[index]
        assert isinstance(creole_lang, Language)
        self.assertTrue(creole_lang.is_creole)
        self.assertGreater(len(creole_lang.loanwords), 0)

    def test_step_6_6_diachronic_language_evolution_and_mutual_intelligibility(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        parent_lang = create_language_for_culture(w, "Commonic", "Old Heartland", random.Random(1))
        sister_lang = create_language_for_culture(w, "Commonic", "Western Valish", random.Random(2), parent_language=parent_lang)
        foreign_lang = create_language_for_culture(w, "Draconic", "High Draconic", random.Random(3))

        mi_initial = compute_mutual_intelligibility(parent_lang, sister_lang)
        mi_foreign = compute_mutual_intelligibility(parent_lang, foreign_lang)
        self.assertGreater(mi_initial, mi_foreign)
        self.assertGreater(mi_initial, 0.55)

        # Apply 5 centuries of sound shifts + loanword borrowing from foreign_lang
        for step in range(5):
            w.year = 200 + step * 180
            evolve_language_step(w, sister_lang, random.Random(10 + step), neighbor_langs=[foreign_lang], emit=eng._emit)

        self.assertEqual(sister_lang.evolution_generation, 5)
        self.assertEqual(sister_lang.evolution_stage, "Modern")
        self.assertGreaterEqual(len(sister_lang.sound_shifts), 5)
        self.assertGreater(len(sister_lang.loanwords), 0)
        self.assertTrue(any(e.event_type == "LANGUAGE_EVOLVED" for e in eng.events))

        mi_after = compute_mutual_intelligibility(parent_lang, sister_lang)
        self.assertLess(mi_after, mi_initial, "Accumulated sound shifts & foreign loanwords should reduce intelligibility")

        # Verify diplomacy offset reflects mutual intelligibility cleanly
        towns = sorted(w.living_settlements(), key=lambda st: st.id)
        s1, s2 = towns[0], towns[1]
        c1 = w.cultures[s1.culture_id]  # type: ignore[index]
        c2 = w.cultures[s2.culture_id]  # type: ignore[index]
        c1.language_family = "Commonic"
        c2.language_family = "Commonic"
        c1.social_values = ["Egalitarian", "Mercantile", "Hospitality"]
        c2.social_values = ["Egalitarian", "Mercantile", "Hospitality"]
        c1.language_id = parent_lang.id
        c2.language_id = parent_lang.id
        dip_same_lang = get_culture_diplomacy_offset(w, s1.faction_id, s2.faction_id)
        c2.language_id = sister_lang.id
        dip_drifted_lang = get_culture_diplomacy_offset(w, s1.faction_id, s2.faction_id)
        self.assertGreater(dip_same_lang, dip_drifted_lang)

    def test_checkpoint_sqlite_web_json_and_cli_languages_and_cultures(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=30, snapshot_interval=10))
        eng.initialize()
        for _ in range(15):
            eng.step_year()

        # Lossless checkpoint preserves world.languages & expanded 11-pillar Cultures
        blob = serialize_engine_state(eng.export_state())
        restored = SimulationEngine.from_state(deserialize_engine_state(blob))
        self.assertEqual(len(restored.world.languages), len(eng.world.languages))
        first_lid = sorted(eng.world.languages.keys())[0]
        self.assertEqual(
            restored.world.languages[first_lid].lexicon,
            eng.world.languages[first_lid].lexicon,
        )

        for _ in range(15):
            eng.step_year()
            restored.step_year()
        r1 = eng.finalize()
        r2 = restored.finalize()
        self.assertEqual(r1.stats["final_population"], r2.stats["final_population"])
        self.assertEqual(len(r1.events), len(r2.events))

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "phase6_lang.db"
            web_path = Path(tmp) / "phase6_web.json"
            save_simulation(r1, db_path, export_jsonl=False)
            export_web_json(r1, web_path)

            langs = load_languages(db_path)
            self.assertGreater(len(langs), 0)
            self.assertIn("word_order", langs[0]["grammar"])
            self.assertEqual(set(langs[0]["lexicon"].keys()), set(CORE_CONCEPTS))

            culs = load_cultures(db_path)
            self.assertGreater(len(culs), 0)
            self.assertIn("clothing_style", culs[0])
            self.assertIn("cuisine_style", culs[0])
            self.assertIn("music_style", culs[0])

            web_data = json.loads(web_path.read_text(encoding="utf-8"))
            self.assertIn("languages", web_data["metadata"])
            self.assertEqual(len(web_data["metadata"]["languages"]), len(langs))

            buf_lang = StringIO()
            with patch("sys.stdout", buf_lang):
                rc1 = cli_main(["languages", str(db_path)])
            self.assertEqual(rc1, 0)
            self.assertIn("=== PROCEDURAL LANGUAGES & EVOLUTION", buf_lang.getvalue())

            buf_cul = StringIO()
            with patch("sys.stdout", buf_cul):
                rc2 = cli_main(["cultures", str(db_path)])
            self.assertEqual(rc2, 0)
            self.assertIn("Material Culture", buf_cul.getvalue())
            self.assertIn("Arts & Music", buf_cul.getvalue())


if __name__ == "__main__":
    unittest.main()
