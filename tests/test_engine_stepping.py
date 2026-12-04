"""Integration tests verifying SimulationEngine.step_year() parity with run() and TickResult contract."""

from __future__ import annotations

import unittest

from simworld import SimulationConfig, SimulationEngine, TickResult


class EngineSteppingIntegrationTests(unittest.TestCase):
    def test_1000_year_run_equals_1000_step_year(self) -> None:
        """1,000 years via run() must match 1,000 manual step_year() calls across all state & RNG."""
        cfg_run = SimulationConfig(seed=42, years=1000, snapshot_interval=10)
        cfg_step = SimulationConfig(seed=42, years=1000, snapshot_interval=10)

        engine_run = SimulationEngine(cfg_run)
        res_run = engine_run.run()

        engine_step = SimulationEngine(cfg_step)
        ticks: list[TickResult] = []
        for _ in range(cfg_step.years):
            tick = engine_step.step_year()
            ticks.append(tick)
            if tick.extinct:
                break
        res_step = engine_step.finalize()

        # 1. Tick count & world top-level state
        self.assertEqual(len(ticks), res_run.years_simulated)
        self.assertEqual(res_step.years_simulated, res_run.years_simulated)
        self.assertEqual(res_step.outcome, res_run.outcome)
        self.assertEqual(res_step.world.year, res_run.world.year)
        self.assertEqual(res_step.world.extinct, res_run.world.extinct)
        self.assertEqual(res_step.world.total_population(), res_run.world.total_population())
        self.assertEqual(res_step.world.weave_stability, res_run.world.weave_stability)
        self.assertEqual(res_step.world.dragon_population, res_run.world.dragon_population)
        self.assertEqual(res_step.world.dragonbond_houses, res_run.world.dragonbond_houses)
        self.assertEqual(res_step.world.extinction_year, res_run.world.extinction_year)
        self.assertEqual(res_step.world.ever_bonded_houses, res_run.world.ever_bonded_houses)
        self.assertEqual(res_step.world.house_founding_years, res_run.world.house_founding_years)

        # 2. Exact RNG internal state + subsequent draw
        self.assertEqual(engine_step.rng.getstate(), engine_run.rng.getstate())
        self.assertEqual(engine_step.rng.random(), engine_run.rng.random())

        # 3. Complete event history (including causality links)
        self.assertEqual(len(res_step.events), len(res_run.events))
        for ev_step, ev_run in zip(res_step.events, res_run.events):
            self.assertEqual(
                (
                    ev_step.id,
                    ev_step.year,
                    ev_step.event_type,
                    ev_step.impact_score,
                    ev_step.actor_ids,
                    ev_step.settlement_id,
                    ev_step.summary,
                    ev_step.cause_event_id,
                    ev_step.cause_relation,
                ),
                (
                    ev_run.id,
                    ev_run.year,
                    ev_run.event_type,
                    ev_run.impact_score,
                    ev_run.actor_ids,
                    ev_run.settlement_id,
                    ev_run.summary,
                    ev_run.cause_event_id,
                    ev_run.cause_relation,
                ),
            )

        # Sum of events yielded across TickResults must equal full event log
        tick_events = [ev for t in ticks for ev in t.events]
        self.assertEqual([ev.id for ev in tick_events], [ev.id for ev in res_run.events])

        # 4. Yearly & settlement snapshots
        self.assertEqual(res_step.snapshots, res_run.snapshots)
        self.assertEqual(res_step.settlement_snapshots, res_run.settlement_snapshots)

        # 5. Settlements (population, food, tech, buildings, culture, diaspora)
        self.assertEqual(
            sorted(res_step.world.settlements.keys()),
            sorted(res_run.world.settlements.keys()),
        )
        for sid in res_run.world.settlements:
            s_step = res_step.world.settlements[sid]
            s_run = res_run.world.settlements[sid]
            self.assertEqual(
                (
                    s_step.name,
                    s_step.alive,
                    s_step.population,
                    s_step.food,
                    s_step.tech_level,
                    s_step.faction_id,
                    s_step.ruler_id,
                    s_step.buildings,
                    s_step.culture_id,
                    s_step.diaspora,
                ),
                (
                    s_run.name,
                    s_run.alive,
                    s_run.population,
                    s_run.food,
                    s_run.tech_level,
                    s_run.faction_id,
                    s_run.ruler_id,
                    s_run.buildings,
                    s_run.culture_id,
                    s_run.diaspora,
                ),
            )

        # 6. Factions & wars
        self.assertEqual(
            sorted(res_step.world.factions.keys()),
            sorted(res_run.world.factions.keys()),
        )
        for fid in res_run.world.factions:
            f_step = res_step.world.factions[fid]
            f_run = res_run.world.factions[fid]
            self.assertEqual(
                (
                    f_step.name,
                    f_step.ruling_house,
                    f_step.tier,
                    f_step.capital_settlement_id,
                    f_step.ruler_id,
                    f_step.ideology,
                    f_step.has_infernal_pact,
                    f_step.alive,
                    f_step.collapsed_year,
                ),
                (
                    f_run.name,
                    f_run.ruling_house,
                    f_run.tier,
                    f_run.capital_settlement_id,
                    f_run.ruler_id,
                    f_run.ideology,
                    f_run.has_infernal_pact,
                    f_run.alive,
                    f_run.collapsed_year,
                ),
            )
        self.assertEqual(len(res_step.world.wars), len(res_run.world.wars))

        # 7. Characters (alive, age, class, level, house, traits)
        self.assertEqual(
            sorted(res_step.world.characters.keys()),
            sorted(res_run.world.characters.keys()),
        )
        for cid in res_run.world.characters:
            c_step = res_step.world.characters[cid]
            c_run = res_run.world.characters[cid]
            self.assertEqual(
                (
                    c_step.name,
                    c_step.alive,
                    c_step.age,
                    c_step.house,
                    c_step.dnd_class,
                    c_step.level,
                    c_step.traits,
                    c_step.settlement_id,
                ),
                (
                    c_run.name,
                    c_run.alive,
                    c_run.age,
                    c_run.house,
                    c_run.dnd_class,
                    c_run.level,
                    c_run.traits,
                    c_run.settlement_id,
                ),
            )

        # 8. Aggregate stats (excluding timing)
        stats_step = {k: v for k, v in res_step.stats.items() if k != "elapsed_seconds"}
        stats_run = {k: v for k, v in res_run.stats.items() if k != "elapsed_seconds"}
        self.assertEqual(stats_step, stats_run)

    def test_step_year_tick_result_contract_and_snapshot_override(self) -> None:
        """Verify TickResult fields, Year-1 auto-init, capture_snapshot override, and extinction no-op."""
        engine = SimulationEngine(SimulationConfig(seed=7, years=50, snapshot_interval=10))

        # Year 1 auto-initializes HUMAN_ARRIVAL and captures the Year-1 snapshot
        tick1 = engine.step_year()
        self.assertEqual(tick1.year, 1)
        self.assertTrue(any(ev.event_type == "HUMAN_ARRIVAL" for ev in tick1.events))
        self.assertIsNotNone(tick1.snapshot)
        self.assertEqual(tick1.snapshot.year, 1)
        self.assertGreater(len(tick1.settlement_snapshots), 0)
        self.assertEqual(tick1.total_population, engine.world.total_population())
        self.assertEqual(tick1.active_settlements, len(engine.world.living_settlements()))

        # Year 2 with capture_snapshot=True forces a streaming snapshot despite snapshot_interval=10
        tick2 = engine.step_year(capture_snapshot=True)
        self.assertEqual(tick2.year, 2)
        self.assertIsNotNone(tick2.snapshot)
        self.assertEqual(tick2.snapshot.year, 2)
        self.assertGreater(len(tick2.settlement_snapshots), 0)

        # Year 3 with capture_snapshot=False suppresses snapshot capture
        tick3 = engine.step_year(capture_snapshot=False)
        self.assertEqual(tick3.year, 3)
        self.assertIsNone(tick3.snapshot)
        self.assertEqual(tick3.settlement_snapshots, [])

        # Post-extinction calls must be safe, idempotent no-ops that do not advance year or RNG
        engine.world.extinct = True
        rng_before = engine.rng.getstate()
        year_before = engine.world.year
        tick_after = engine.step_year()
        self.assertTrue(tick_after.extinct)
        self.assertEqual(tick_after.year, year_before)
        self.assertEqual(tick_after.events, [])
        self.assertIsNone(tick_after.snapshot)
        self.assertEqual(tick_after.settlement_snapshots, [])
        self.assertEqual(engine.rng.getstate(), rng_before)


if __name__ == "__main__":
    unittest.main()
