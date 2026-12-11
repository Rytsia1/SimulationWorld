"""Tests for Pirates, Corsairs, Pirate Havens, Privateers, Pirate Republics & Free Mercenary Companies."""

from __future__ import annotations

import json
import os
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from simworld.config import SimulationConfig
from simworld.corsairs import (
    _company_loyalty_score,
    _step_mercenary_companies,
    _step_pirate_havens,
    get_faction_mercenary_military_bonus,
    get_pirate_sea_risk_bonus,
    initialize_mercenary_companies,
)
from simworld.diplomacy import create_faction_for_settlement
from simworld.engine import SimulationEngine
from simworld.models import PirateHaven, TradeRoute, War
from simworld.overview import build_overview
from simworld.persistence import SessionStore
from simworld.storage import export_web_json, save_simulation
from simworld.updates import serialize_settlement_snapshot


class TestCorsairsAndMercenaries(unittest.TestCase):
    def test_deterministic_mercenary_init_and_loyalty_scoring(self) -> None:
        e1 = SimulationEngine(SimulationConfig(seed=42, years=5))
        e1.initialize()
        e2 = SimulationEngine(SimulationConfig(seed=42, years=5))
        e2.initialize()

        self.assertEqual(len(e1.world.mercenary_companies), 5)
        sig1 = [(m.id, m.name, m.captain_name, tuple(m.captain_traits), m.strength) for m in e1.world.mercenary_companies.values()]
        sig2 = [(m.id, m.name, m.captain_name, tuple(m.captain_traits), m.strength) for m in e2.world.mercenary_companies.values()]
        self.assertEqual(sig1, sig2)

        mc = next(iter(e1.world.mercenary_companies.values()))
        mc.reputation = 50.0
        mc.captain_traits = ["honest", "just", "stubborn"]
        mc.captain_flaws = []
        mc.captain_ambition = "DYNASTIC_ARCHITECT"
        loyal_score = _company_loyalty_score(mc)

        mc.captain_traits = ["greedy", "deceitful", "ambitious"]
        mc.captain_flaws = ["INFERIORITY_COMPLEX"]
        mc.captain_ambition = "USURP_POWER"
        treach_score = _company_loyalty_score(mc)
        self.assertGreater(loyal_score, treach_score + 0.5)

    def test_pirate_haven_raids_privateer_and_republic_evolution(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=20))
        eng.initialize()
        world = eng.world
        living = world.living_settlements()
        s1, s2 = living[0], living[1]

        # Seed an active SEA trade route + an active war for Privateer commissioning
        tid = world.allocate_trade_route_id()
        world.trade_routes[tid] = TradeRoute(
            id=tid,
            exporter_settlement_id=s1.id,
            importer_settlement_id=s2.id,
            commodity="maritime_salt",
            commodity_label="Maritime Salt & Spices",
            route_mode="SEA",
            established_year=1,
            status="ACTIVE",
        )
        wid = world.allocate_war_id()
        world.wars[wid] = War(
            id=wid,
            attacker_faction_id=s1.faction_id,
            defender_faction_id=s2.faction_id,
            start_year=1,
            casus_belli="maritime dispute",
            active=True,
        )

        # Spawn Pirate Haven & confirm sea risk rises
        world.year = 35
        for s_seed in range(1, 80):
            if world.pirate_havens:
                break
            _step_pirate_havens(world, random.Random(s_seed), eng._emit, eng._spawn_and_register_char, create_faction_for_settlement, 20)
        self.assertGreater(len(world.pirate_havens), 0)
        h = next(iter(world.pirate_havens.values()))
        self.assertGreater(get_pirate_sea_risk_bonus(world, h.x, h.y), 0.0)

        # Advance to Pirate Republic evolution (age >= 45, plunder >= 180)
        world.year = h.founded_year + 55
        h.plunder = 260.0
        h.fleet_strength = 75.0
        for s_seed in range(1, 80):
            if h.status == "PIRATE_REPUBLIC":
                break
            _step_pirate_havens(world, random.Random(s_seed), eng._emit, eng._spawn_and_register_char, create_faction_for_settlement, 30)
        self.assertEqual(h.status, "PIRATE_REPUBLIC")
        self.assertIsNotNone(h.republic_settlement_id)
        rep_st = world.settlements[h.republic_settlement_id]
        self.assertTrue(rep_st.is_pirate_republic)

    def test_mercenary_hiring_combat_bonus_and_bankruptcy_betrayal(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=20))
        eng.initialize()
        world = eng.world
        living = world.living_settlements()
        f1 = world.factions[living[0].faction_id]
        f2 = world.factions[living[1].faction_id]
        wid = world.allocate_war_id()
        world.wars[wid] = War(
            id=wid, attacker_faction_id=f1.id, defender_faction_id=f2.id,
            start_year=1, casus_belli="border clash", active=True,
        )

        # Hire a Free Company
        for s_seed in range(1, 50):
            _step_mercenary_companies(world, random.Random(s_seed), eng._emit, eng._spawn_and_register_char, create_faction_for_settlement)
            if any(m.status == "HIRED" for m in world.mercenary_companies.values()):
                break
        hired = next(m for m in world.mercenary_companies.values() if m.status == "HIRED")
        self.assertGreaterEqual(get_faction_mercenary_military_bonus(world, hired.hired_by_faction_id), 0.16)

        # Bankrupt the employer and make captain greedy/deceitful -> verify betrayal triggers!
        emp_id = hired.hired_by_faction_id
        for st in world.faction_settlements(emp_id):
            st.food = 10.0
            st.trade_unrest = 75.0
            st.trade_shock_years = 8
        hired.captain_traits = ["greedy", "deceitful", "ambitious"]
        hired.captain_ambition = "USURP_POWER"
        hired.reputation = 20.0
        for s_seed in range(1, 60):
            if world.mercenary_betrayals_total > 0:
                break
            _step_mercenary_companies(world, random.Random(s_seed), eng._emit, eng._spawn_and_register_char, create_faction_for_settlement)
        self.assertGreater(world.mercenary_betrayals_total, 0)

    def test_persistence_overview_web_json_and_cli_corsairs_round_trip(self) -> None:
        eng = SimulationEngine(SimulationConfig(seed=42, years=260))
        res = eng.run()

        ov = build_overview(res.world, res.events)
        self.assertEqual(len(ov["mercenaryCompanies"]), 5)
        self.assertIn("pirateHavens", ov)

        ss_dict = serialize_settlement_snapshot(res.settlement_snapshots[-1])
        for k in ("isPirateRepublic", "isMercenaryPrincipality", "pirateThreat", "hiredMercenaryName"):
            self.assertIn(k, ss_dict)

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "corsairs_test.db"
            json_path = Path(tmp) / "corsairs_web.json"
            save_simulation(res, db_path)
            export_web_json(res, json_path)

            meta = json.loads(json_path.read_text(encoding="utf-8"))["metadata"]
            self.assertEqual(len(meta["mercenaryCompanies"]), 5)
            self.assertIn("pirateHavens", meta)

            store = SessionStore(Path(tmp) / "sessions.db")
            sid = "corsairs_ckpt"
            store.upsert_session(session_id=sid, seed=42, current_year=260, status="PAUSED")
            store.save_checkpoint(sid, eng, seq=260, reason="test")
            _, restored = store.restore_engine(sid)
            self.assertEqual(len(restored.world.mercenary_companies), 5)
            self.assertEqual(len(restored.world.pirate_havens), len(res.world.pirate_havens))

            proc = subprocess.run(
                [sys.executable, "-m", "simworld", "corsairs", str(db_path), "--json"],
                capture_output=True,
                text=True,
                check=True,
                env={"PYTHONPATH": "src", **os.environ},
            )
            cli_data = json.loads(proc.stdout)
            self.assertEqual(len(cli_data["mercenaryCompanies"]), 5)
            self.assertIn("pirateHavens", cli_data)


if __name__ == "__main__":
    unittest.main()
