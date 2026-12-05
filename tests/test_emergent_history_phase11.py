"""Phase 11 (Steps 11.1-11.5) tests: Emergent Historical Generation, Causality, Dependencies,
Consequences, Living Historical Memory, and Historical Consistency Validation."""

from __future__ import annotations

import json
import random
import tempfile
import unittest
from pathlib import Path

from simworld.causality import CausalityTracker, EVENT_SUBSYSTEM
from simworld.cli import main as cli_main
from simworld.engine import SimulationConfig, SimulationEngine
from simworld.history import (
    ConsequenceCategory,
    HistoricalConsistencyValidator,
    HistoricalMemoryRecord,
    MemoryKind,
    evaluate_event_dependencies,
    update_historical_memory_20y,
)
from simworld.models import EventLog
from simworld.persistence import deserialize_engine_state, serialize_engine_state
from simworld.storage import (
    export_web_json,
    load_historical_consequences,
    load_historical_memories,
    load_historical_validations,
    save_simulation,
)


class Phase11EmergentHistoryTests(unittest.TestCase):
    def test_step_11_1_expanded_causality_links_phase_4_to_11_events(self) -> None:
        tracker = CausalityTracker()
        e1 = EventLog(year=50, event_type="CITY_SACKED", impact_score=8, actor_ids=[], settlement_id=1, summary="Sack", id=1)
        e2 = EventLog(year=55, event_type="WAR_CONSEQUENCE_BORDER_SHIFT", impact_score=7, actor_ids=[], settlement_id=1, summary="Border shift", id=2)
        e3 = EventLog(year=60, event_type="DUNGEON_DELVED", impact_score=6, actor_ids=[], settlement_id=1, summary="Delved", id=3)
        e4 = EventLog(year=80, event_type="LEGACY_TRADITION_FOUNDED", impact_score=6, actor_ids=[], settlement_id=1, summary="Tradition", id=4)

        for ev in (e1, e2, e3, e4):
            tracker.link_event(ev)

        self.assertEqual(e2.cause_event_id, 1)
        self.assertEqual(e2.cause_relation, "ANNEXED_AFTER")
        self.assertEqual(e4.cause_event_id, 3)
        self.assertEqual(e4.cause_relation, "INSPIRED_BY")
        self.assertEqual(EVENT_SUBSYSTEM["HISTORICAL_LEGEND_BORN"], "MEMORY")
        self.assertEqual(EVENT_SUBSYSTEM["MAGICAL_DISCOVERY_MADE"], "MAGIC")

    def test_step_11_2_six_factor_event_dependencies(self) -> None:
        engine = SimulationEngine(SimulationConfig(seed=42, years=10))
        engine.initialize()
        world = engine.world
        s = world.living_settlements()[0]

        base = evaluate_event_dependencies(world, s, ())
        self.assertGreaterEqual(base.composite_pressure, 0.0)
        self.assertLessEqual(base.composite_pressure, 1.0)
        self.assertIn(
            base.dominant_driver,
            ("world_state", "previous_events", "character_decisions", "political", "economic", "environmental"),
        )

        # Stress world state, previous events, and economy -> pressure must rise noticeably
        world.weave_stability = 20.0
        world.fiend_threat = 75.0
        s.food = 0.0
        s.trade_unrest = 80.0
        stressed = evaluate_event_dependencies(
            world,
            s,
            {"WAR_DECLARED", "CITY_SACKED", "TRADE_SUPPLY_SHOCK", "SPELLPLAGUE_TRIGGERED"},
        )
        self.assertGreater(stressed.world_state_score, base.world_state_score)
        self.assertGreater(stressed.previous_events_score, base.previous_events_score)
        self.assertGreater(stressed.economic_score, base.economic_score)
        self.assertGreater(stressed.composite_pressure, base.composite_pressure)

    def test_step_11_3_and_11_4_consequences_and_living_historical_memory(self) -> None:
        engine = SimulationEngine(SimulationConfig(seed=42, years=260))
        res = engine.run()
        world = res.world

        # Long-term consequences recorded with valid 6-factor dependency snapshots
        self.assertGreater(len(world.historical_consequences), 0)
        for cons in world.historical_consequences.values():
            self.assertIsInstance(cons.category, ConsequenceCategory)
            self.assertIn("composite_pressure", cons.dependency_snapshot)
            self.assertIn("dominant_driver", cons.dependency_snapshot)

        # Historical memories born organically
        self.assertGreater(len(world.historical_memories), 0)

        # Verify distortion / misinterpretation explicitly over centuries
        s = world.living_settlements()[0]
        s.archive_level = 0
        mid = world.allocate_memory_id()
        world.historical_memories[mid] = HistoricalMemoryRecord(
            id=mid,
            kind=MemoryKind.FALLEN_KINGDOM,
            subject_type="faction",
            subject_id="faction:test_old",
            subject_name="Ancient Kingdom of Testoria",
            holder_settlement_id=s.id,
            holder_culture_id=s.culture_id,
            origin_year=10,
            recorded_year=20,
            accuracy=0.56,
            distorted=False,
            narrative="Original accurate chronicle.",
        )
        # Mark one language extinct long ago so FORGOTTEN_LANGUAGE triggers cleanly
        first_lang = next(iter(world.languages.values()))
        first_lang.extinct_year = 40

        world.year = 300
        emitted: list[str] = []
        update_historical_memory_20y(
            world,
            res.events,
            random.Random(11),
            lambda et, imp, msg, act, sid: emitted.append(et),
        )
        self.assertTrue(
            any(m.distorted and m.misinterpreted_version for m in world.historical_memories.values()),
            "Expected at least one historical memory to distort into a misinterpretation",
        )
        self.assertIn("HISTORY_MISINTERPRETED", emitted)
        self.assertIn("ANCIENT_LANGUAGE_FORGOTTEN", emitted)

    def test_step_11_5_historical_consistency_validator_all_five_invariants(self) -> None:
        engine = SimulationEngine(SimulationConfig(seed=42, years=200))
        res = engine.run()
        world = res.world

        # Live 200-year simulation must pass all 5 historical consistency invariants cleanly
        report = HistoricalConsistencyValidator.validate_timeline(world, res.events)
        self.assertTrue(report.valid, [i.message for i in report.issues])
        self.assertTrue(res.stats["historical_consistency_valid"])

        # Negative test: inject 1 violation for each of the 5 invariants
        ch = next(iter(world.characters.values()))
        bad_events = list(res.events) + [
            EventLog(
                year=ch.birth_year - 10,
                event_type="MAJOR_BATTLE",
                impact_score=7,
                actor_ids=[ch.id],
                settlement_id=ch.settlement_id,
                summary="Impossible pre-birth battle",
                id=999999,
            )
        ]
        fac = next(iter(world.factions.values()))
        fac.ruler_id = 888888  # missing ruler
        st = next(iter(world.settlements.values()))
        st.region_id = 777777  # missing region
        art = next(iter(world.artifacts.values()))
        art.history.append({"year": art.origin_year - 50, "event": "LOOTED", "race": "Human", "detail": "Impossible"})
        anc = world.canon_registry.list_anchors()[0]
        anc.triggered = True
        anc.triggered_event_id = 666666  # missing anchor event

        bad_report = HistoricalConsistencyValidator.validate_timeline(world, bad_events)
        self.assertFalse(bad_report.valid)
        codes = {i.code for i in bad_report.issues}
        self.assertIn("CHARACTER_BEFORE_BIRTH", codes)
        self.assertIn("INVALID_DYNASTY_RULER", codes)
        self.assertIn("SETTLEMENT_MISSING_REGION", codes)
        self.assertIn("ARTIFACT_EVENT_BEFORE_CREATION", codes)
        self.assertIn("ANCHOR_EVENT_MISSING", codes)

    def test_full_parity_checkpoint_sqlite_web_json_and_cli_history(self) -> None:
        engine = SimulationEngine(SimulationConfig(seed=42, years=160))
        res = engine.run()

        # 1. Lossless checkpoint round-trip
        blob = serialize_engine_state(engine.export_state())
        restored = SimulationEngine.from_state(deserialize_engine_state(blob))
        self.assertEqual(len(restored.world.historical_consequences), len(res.world.historical_consequences))
        self.assertEqual(len(restored.world.historical_memories), len(res.world.historical_memories))

        # 2. SQLite + Web JSON + CLI
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "phase11.db"
            web_path = Path(td) / "phase11_web.json"
            save_simulation(res, db_path, export_jsonl=False)
            export_web_json(res, web_path)

            conseqs = load_historical_consequences(db_path)
            mems = load_historical_memories(db_path)
            vals = load_historical_validations(db_path)

            self.assertEqual(len(conseqs), len(res.world.historical_consequences))
            self.assertEqual(len(mems), len(res.world.historical_memories))
            self.assertEqual(len(vals), 0)

            web = json.loads(web_path.read_text(encoding="utf-8"))
            self.assertIn("emergentHistory", web["metadata"])
            self.assertTrue(web["metadata"]["emergentHistory"]["consistencyValid"])

            # CLI exit codes
            self.assertEqual(cli_main(["history", str(db_path)]), 0)
            self.assertEqual(cli_main(["history", str(db_path), "--json"]), 0)


if __name__ == "__main__":
    unittest.main()
