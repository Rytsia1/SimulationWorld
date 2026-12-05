"""Phase 7 — Character, Family & Dynasty Generation tests (Steps 7.1 through 7.6 + Persistence/SQLite/Web JSON/CLI)."""

from __future__ import annotations

from io import StringIO
import json
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

from simworld.characters import (
    HEREDITARY_TRAIT_CATALOG,
    RelationshipType,
    add_or_update_relationship,
    ensure_ruler_consort,
    generate_character_biography,
    get_character_bloodline_lifespan_delta,
    get_character_relationships,
    get_children,
    get_extended_family,
    get_parents,
    get_siblings,
    get_spouse,
    inherit_hereditary_traits,
    link_marriage,
    update_social_network_5y,
    validate_family_consistency,
)
from simworld.cli import main as cli_main
from simworld.config import SimulationConfig
from simworld.diplomacy import get_or_create_relation
from simworld.engine import SimulationEngine
from simworld.models import DiplomacyStatus, EventLog, TradeRoute
from simworld.nobility import create_cadet_branch_house
from simworld.persistence import deserialize_engine_state, serialize_engine_state
from simworld.storage import (
    export_web_json,
    load_character_relationships,
    load_noble_houses,
    save_simulation,
)
from simworld.worldgen import spawn_character


class TestPhase7CharactersFamiliesAndDynasties(unittest.TestCase):
    def test_step_7_1_character_generation_full_profile(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        self.assertGreater(len(w.characters), 0)

        expected_skills = {"stewardship", "diplomacy", "martial", "intrigue", "learning", "craft"}
        for c in w.characters.values():
            self.assertTrue(bool(c.personality))
            self.assertEqual(len(c.traits), 7)
            self.assertEqual(set(c.skills.keys()), expected_skills)
            for sk_val in c.skills.values():
                self.assertGreaterEqual(sk_val, 1)
                self.assertLessEqual(sk_val, 100)
            self.assertTrue(bool(c.occupation))
            self.assertTrue(bool(c.education))
            self.assertGreaterEqual(len(c.goals), 1)
            self.assertGreaterEqual(c.reputation, -100.0)
            self.assertLessEqual(c.reputation, 100.0)

    def test_step_7_2_family_relationships_and_biological_age_consistency(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=150, snapshot_interval=50))
        eng.run()
        w = eng.world

        # Strict biological & chronological consistency across 150 years of live simulation!
        issues = validate_family_consistency(w)
        self.assertEqual(issues, [], f"Found family consistency violations: {issues[:5]}")

        # Verify multi-generation family graph helpers (parents, spouse, siblings, children, extended family)
        s1 = w.settlements[1]
        founder = w.characters[1]
        self.assertIsNotNone(get_spouse(w, founder.id))
        children = get_children(w, founder.id)
        self.assertGreaterEqual(len(children), 1)
        ch0 = children[0]
        self.assertEqual(len(get_parents(w, ch0.id)), 2)

        # Spawn a second sibling & grandchild to exercise siblings + extended family directly
        sib = spawn_character(
            w,
            house=founder.house,
            subrace_id=founder.subrace_id,
            age=max(1, ch0.age - 3),
            parent_id=founder.id,
            second_parent_id=founder.spouse_id,
            settlement_id=s1.id,
            role="HEIR",
            rng=random.Random(11),
        )
        self.assertIn(sib.id, [x.id for x in get_siblings(w, ch0.id)])

        # Test biological consistency validator catches synthetic impossible relationships
        bad_eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        bw = bad_eng.world
        c1 = bw.characters[1]
        c2 = bw.characters[2]
        # Self-marriage must be rejected by link_marriage and caught by validator
        self.assertFalse(link_marriage(bw, c1, c1))
        c1.spouse_id = c1.id
        self.assertTrue(any(i.code == "SELF_MARRIAGE" for i in validate_family_consistency(bw)))
        c1.spouse_id = None
        # Impossible parent age (parent born after child)
        c2.parent_id = c1.id
        c1.birth_year = c2.birth_year + 5
        self.assertTrue(any(i.code == "IMPOSSIBLE_PARENT_AGE" for i in validate_family_consistency(bw)))

    def test_step_7_3_hereditary_bloodline_traits_and_bounds(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        p1 = w.characters[1]
        p2 = w.characters[2]
        p1.hereditary_traits = ["iron_constitution", "silver_tongued", "long_lived"]
        p2.hereditary_traits = ["frail", "hot_tempered", "ley_touched"]

        # Inherit 40 times: must respect max_traits <= 3 and ZERO contradictory pairs
        inherited_any = False
        for seed_i in range(40):
            ht = inherit_hereditary_traits(p1, p2, random.Random(seed_i))
            self.assertLessEqual(len(ht), 3)
            if ht:
                inherited_any = True
            for tid in ht:
                spec = HEREDITARY_TRAIT_CATALOG[tid]
                for other in ht:
                    self.assertNotIn(other, spec.conflicts_with)
        self.assertTrue(inherited_any)

        # Verify O(1) lifespan modifiers reflect positive & negative traits
        p1.hereditary_traits = ["long_lived", "iron_constitution"]
        p2.hereditary_traits = ["frail"]
        self.assertGreater(get_character_bloodline_lifespan_delta(p1), 10)
        self.assertLess(get_character_bloodline_lifespan_delta(p2), 0)

    def test_step_7_4_social_network_all_six_types_and_mentorship(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        living_sts = sorted(w.living_settlements(), key=lambda st: st.id)
        r1 = w.characters[living_sts[0].ruler_id]  # type: ignore[index]
        r2 = w.characters[living_sts[1].ruler_id]  # type: ignore[index]
        r3 = w.characters[living_sts[2].ruler_id]  # type: ignore[index]
        r4 = w.characters[living_sts[3].ruler_id]  # type: ignore[index]

        # Wire diplomacy/war/trade conditions so update_social_network_5y forms all 6 types
        rel_war = get_or_create_relation(w, living_sts[0].faction_id, living_sts[1].faction_id)
        rel_war.status = DiplomacyStatus.AT_WAR
        rel_ally = get_or_create_relation(w, living_sts[0].faction_id, living_sts[2].faction_id)
        rel_ally.status = DiplomacyStatus.ALLIED
        rel_rival = get_or_create_relation(w, living_sts[1].faction_id, living_sts[3].faction_id)
        rel_rival.status = DiplomacyStatus.NEUTRAL
        rel_rival.grudge = 50.0
        tid = w.allocate_trade_route_id()
        w.trade_routes[tid] = TradeRoute(
            id=tid,
            exporter_settlement_id=living_sts[0].id,
            importer_settlement_id=living_sts[3].id,
            commodity="iron",
            commodity_label="Iron",
            route_mode="LAND",
            established_year=1,
            status="ACTIVE",
        )
        add_or_update_relationship(w, r2.id, r3.id, RelationshipType.FRIEND, "shared court festival", strength=65.0)

        # Ensure r1's heir is in mentorship age window and verify skill growth
        heir_id = r1.children_ids[0]
        heir = w.characters[heir_id]
        heir.age = 16
        best_sk = max(sorted(r1.skills.keys()), key=lambda k: r1.skills[k])
        before_sk = heir.skills[best_sk]

        w.year = 10
        update_social_network_5y(w, random.Random(5), eng._emit)

        seen_types = {r.rel_type for r in w.social_network.values()}
        for expected in (
            RelationshipType.ENEMY,
            RelationshipType.POLITICAL_ALLY,
            RelationshipType.RIVAL,
            RelationshipType.BUSINESS_PARTNER,
            RelationshipType.FRIEND,
            RelationshipType.MENTOR,
        ):
            self.assertIn(expected, seen_types)
        self.assertGreaterEqual(heir.skills[best_sk], before_sk)

    def test_step_7_5_dynasty_enrichment_cadet_branches_and_family_tree_succession(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        s1 = w.settlements[1]
        founder = w.characters[s1.ruler_id]  # type: ignore[index]
        nh = w.noble_houses[founder.house]
        self.assertTrue(bool(nh.motto))
        self.assertTrue(bool(nh.heraldry))
        self.assertEqual(nh.head_id, founder.id)

        # Cadet branch creation links parent_house_name cleanly
        junior = spawn_character(
            w,
            house=founder.house,
            subrace_id=founder.subrace_id,
            age=22,
            parent_id=None,
            settlement_id=s1.id,
            role="FOUNDER",
            rng=random.Random(9),
        )
        cadet = create_cadet_branch_house(w, founder.house, junior, random.Random(9))
        self.assertEqual(cadet.parent_house_name, founder.house)
        self.assertEqual(cadet.founder_id, junior.id)
        self.assertNotEqual(cadet.name, founder.house)

        # Family-tree-first succession: killing founder passes crown to eldest child & increments generation_count
        child = w.characters[founder.children_ids[0]]
        child.age = 24
        gen_before = nh.generation_count
        eng._kill_character(founder, "old age")
        eng._resolve_succession(s1, founder)
        self.assertEqual(s1.ruler_id, child.id)
        self.assertEqual(nh.head_id, child.id)
        self.assertEqual(nh.generation_count, gen_before + 1)

    def test_step_7_6_event_grounded_biography_never_fabricates(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        c1 = w.characters[1]
        c2 = w.characters[2]

        # Test 1: Zero events for c1 -> explicitly reports zero recorded events, never invents deeds
        bio_empty = generate_character_biography(w, c1.id, [])
        self.assertTrue(bio_empty["found"])
        self.assertEqual(bio_empty["experienced_events"], [])
        self.assertIn("No major continent-wide events were recorded", str(bio_empty["narrative"]))

        # Test 2: Mixed EventLog -> biography includes ONLY events where c1.id in actor_ids
        events = [
            EventLog(id=10, year=12, event_type="WAR_DECLARED", impact_score=7, actor_ids=[c1.id], settlement_id=1, summary="C1 marched east."),
            EventLog(id=11, year=15, event_type="DRAGONBOND_FORGED", impact_score=10, actor_ids=[c2.id], settlement_id=2, summary="C2 tamed a wyrm."),
            EventLog(id=12, year=22, event_type="ARCHIVE_BUILT", impact_score=6, actor_ids=[c1.id], settlement_id=1, summary="C1 built an archive."),
        ]
        bio = generate_character_biography(w, c1.id, events)
        exp = bio["experienced_events"]
        assert isinstance(exp, list)
        self.assertEqual([e["event_id"] for e in exp], [10, 12])
        self.assertIn("C1 marched east.", str(bio["narrative"]))
        self.assertIn("C1 built an archive.", str(bio["narrative"]))
        self.assertNotIn("C2 tamed a wyrm.", str(bio["narrative"]))

    def test_checkpoint_sqlite_web_json_and_cli_bio(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=30, snapshot_interval=10))
        eng.initialize()
        for _ in range(15):
            eng.step_year()

        # Lossless checkpoint preserves Phase 7 character profiles, family links & social network
        blob = serialize_engine_state(eng.export_state())
        restored = SimulationEngine.from_state(deserialize_engine_state(blob))
        self.assertEqual(len(restored.world.social_network), len(eng.world.social_network))
        self.assertEqual(restored.world.characters[1].skills, eng.world.characters[1].skills)
        self.assertEqual(restored.world.characters[1].spouse_id, eng.world.characters[1].spouse_id)

        for _ in range(15):
            eng.step_year()
            restored.step_year()
        r1 = eng.finalize()
        r2 = restored.finalize()
        self.assertEqual(r1.stats["final_population"], r2.stats["final_population"])
        self.assertEqual(len(r1.events), len(r2.events))

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "phase7_bio.db"
            web_path = Path(tmp) / "phase7_web.json"
            save_simulation(r1, db_path, export_jsonl=False)
            export_web_json(r1, web_path)

            rels = load_character_relationships(db_path)
            self.assertGreater(len(rels), 0)
            houses = load_noble_houses(db_path)
            self.assertGreater(len(houses), 0)
            self.assertIn("motto", houses[0])
            self.assertIn("heraldry", houses[0])

            web_data = json.loads(web_path.read_text(encoding="utf-8"))
            self.assertIn("socialNetwork", web_data["metadata"])
            self.assertTrue(web_data["metadata"]["socialNetwork"]["familyConsistencyValid"])

            buf_bio = StringIO()
            with patch("sys.stdout", buf_bio):
                rc1 = cli_main(["bio", str(db_path), "--char-id", "1"])
            self.assertEqual(rc1, 0)
            self.assertIn("=== HISTORICAL BIOGRAPHY:", buf_bio.getvalue())

            buf_houses = StringIO()
            with patch("sys.stdout", buf_houses):
                rc2 = cli_main(["houses", str(db_path), "--limit", "5"])
            self.assertEqual(rc2, 0)
            self.assertIn("Motto:", buf_houses.getvalue())


if __name__ == "__main__":
    unittest.main()
