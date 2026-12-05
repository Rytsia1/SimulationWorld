"""Advanced world scale: continents, sea travel, overseas trade, envoys, determinism and persistence."""

from __future__ import annotations

import json
import random
import tempfile
import unittest
from collections import deque
from pathlib import Path
from unittest import mock

from simworld.config import SimulationConfig
from simworld.diplomacy import get_or_create_relation, resolve_envoy_arrival, step_diplomacy_phase
from simworld.engine import SimulationEngine
from simworld.maritime import (
    establish_contact,
    in_contact,
    launch_journey,
    near_coast,
    travel,
    update_maritime,
)
from simworld.models import Biome, DiplomacyStatus
from simworld.persistence import deserialize_engine_state, serialize_engine_state
from simworld.storage import export_web_json
from simworld.trade import _check_blocking_condition, establish_trade_route
from simworld.world_map import generate_world_map


def _recorder():
    events: list[str] = []

    def emit(event_type, impact, summary, actor_ids=None, settlement_id=None, *a, **k):
        events.append(event_type)

    return events, emit


def _engine(years: int = 1, seed: int = 42) -> SimulationEngine:
    return SimulationEngine(SimulationConfig(seed=seed, years=years))


def _by_name(world, name):
    return next(s for s in world.settlements.values() if s.name == name)


class TestContinents(unittest.TestCase):
    def test_every_seed_and_size_has_connected_continents(self) -> None:
        for size in (48, 60, 80):
            for seed in (1, 2, 3):
                wm = generate_world_map(seed, size, size)
                big = [c for c in wm.continents if c.tile_count >= 40]
                self.assertGreaterEqual(len(big), 2, (seed, size))
                for c in wm.continents:
                    tiles = [(t.x, t.y) for t in wm.tiles if t.continent_id == c.id]
                    self.assertEqual(len(tiles), c.tile_count)
                    seen, q = {tiles[0]}, deque([tiles[0]])
                    while q:
                        x, y = q.popleft()
                        for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                            if n not in seen and wm.continent_of(*n) == c.id:
                                seen.add(n)
                                q.append(n)
                    self.assertEqual(len(seen), c.tile_count, "continent must be 4-connected")
                for t in wm.tiles:
                    self.assertEqual(t.biome == Biome.OCEAN, t.continent_id == 0)
                for lane in wm.sea_lanes:
                    self.assertIs(wm.lane_between(lane.a, lane.b), wm.lane_between(lane.b, lane.a))


class TestTravel(unittest.TestCase):
    def test_land_sea_and_unreachable(self) -> None:
        w = _engine().world
        wm = w.world_map
        riftfall = _by_name(w, "Riftfall Haven")
        shell = _by_name(w, "Shellhaven")
        r = travel(w, riftfall.x, riftfall.y, shell.x, shell.y)
        self.assertEqual((r.mode, r.overseas), ("LAND", False))

        main = wm.continent_by_id(1)
        other = next(c for c in wm.continents if c.id != 1 and wm.lane_between(1, c.id) and not c.is_islet)

        def coast(cid):
            return next(t for t in wm.tiles if t.continent_id == cid and near_coast(wm, t.x, t.y, 2))

        def inland(cid):
            return next(t for t in wm.tiles if t.continent_id == cid and not near_coast(wm, t.x, t.y, 3))

        a, b = coast(main.id), coast(other.id)
        sea = travel(w, a.x, a.y, b.x, b.y)
        self.assertEqual((sea.mode, sea.overseas), ("SEA", True))
        i = inland(main.id)
        self.assertIsNone(travel(w, i.x, i.y, b.x, b.y))


class TestContactAndEnvoys(unittest.TestCase):
    def test_no_relation_before_contact_then_envoy_alliance(self) -> None:
        eng = _engine()
        w = eng.world
        events, emit = _recorder()
        home = _by_name(w, "Riftfall Haven").faction_id
        far = _by_name(w, "Gulllanding").faction_id
        self.assertFalse(in_contact(w, home, far))
        w.diplomacy.clear()
        step_diplomacy_phase(w, random.Random(1), emit)
        self.assertNotIn((min(home, far), max(home, far)), w.diplomacy)

        self.assertTrue(establish_contact(w, home, far, emit))
        self.assertIn("FIRST_CONTACT", events)
        self.assertTrue(in_contact(w, home, far))

        rel = get_or_create_relation(w, home, far)
        rel.score, rel.status = 60.0, DiplomacyStatus.NEUTRAL
        src, dst = w.factions[home], w.factions[far]
        dcap = w.settlements[dst.capital_settlement_id]
        j = launch_journey(
            w, "ENVOY", w.settlements[src.capital_settlement_id], dcap.x, dcap.y,
            target_faction_id=far, payload={"proposal": "ALLIANCE"},
        )
        self.assertIsNotNone(j)
        self.assertGreater(j.arrive_year, j.depart_year)
        resolve_envoy_arrival(w, j, random.Random(1), emit)
        self.assertIn("ALLIANCE_FORMED", events)
        self.assertEqual(rel.status, DiplomacyStatus.ALLIED)

    def test_explorers_discover_continent(self) -> None:
        eng = _engine()
        w = eng.world
        events, emit = _recorder()
        home = _by_name(w, "Riftfall Haven")
        far = _by_name(w, "Gulllanding")
        j = launch_journey(w, "EXPLORERS", home, far.x, far.y)
        self.assertIsNotNone(j)
        rng = random.Random(3)
        with mock.patch("simworld.maritime._loss_chance", return_value=0.0):
            for _ in range(80):
                w.year += 1
                update_maritime(w, rng, emit, eng._journey_handlers())
                if not w.journeys:
                    break
        self.assertIn("CONTINENT_DISCOVERED", events)
        self.assertIn(w.world_map.continent_of(far.x, far.y), w.factions[home.faction_id].known_continents)


class TestOverseasTrade(unittest.TestCase):
    def test_overseas_route_needs_contact_and_embargo_blocks(self) -> None:
        w = _engine().world
        events, emit = _recorder()
        imp = _by_name(w, "Gulllanding")  # COASTAL, secondary continent
        exp = _by_name(w, "Onyxhall")  # UNDERGROUND, main continent
        exp.population = max(exp.population, 200)
        imp.population = max(imp.population, 200)
        self.assertTrue(travel(w, exp.x, exp.y, imp.x, imp.y).overseas)
        with mock.patch("simworld.trade.naval_reach", return_value=999.0):
            self.assertIsNone(establish_trade_route(w, exp, imp, emit), "no contact -> no overseas trade")
            establish_contact(w, exp.faction_id, imp.faction_id, emit)
            route = establish_trade_route(w, exp, imp, emit)
        self.assertIsNotNone(route)
        self.assertTrue(route.overseas)
        self.assertGreater(route.distance, 0)

        rel = get_or_create_relation(w, exp.faction_id, imp.faction_id)
        rel.embargo = True
        cause, _, _ = _check_blocking_condition(w, route, exp, imp, random.Random(1))
        self.assertEqual(cause, "hostile diplomatic embargo")


class TestDeterminismAndPersistence(unittest.TestCase):
    def test_same_seed_same_history(self) -> None:
        def run():
            e = SimulationEngine(SimulationConfig(seed=7, years=120))
            res = e.run()
            wm = e.world.world_map
            return (
                [(ev.year, ev.event_type, ev.summary) for ev in res.events],
                sorted(e.world.journeys),
                [(c.id, c.tile_count) for c in wm.continents],
            )

        self.assertEqual(run(), run())

    def test_checkpoint_roundtrip_keeps_geography_and_journeys(self) -> None:
        eng = _engine()
        w = eng.world
        home, far = _by_name(w, "Riftfall Haven"), _by_name(w, "Gulllanding")
        launch_journey(w, "EXPLORERS", home, far.x, far.y)
        blob = serialize_engine_state(eng.export_state())
        w2 = SimulationEngine.from_state(deserialize_engine_state(blob)).world
        self.assertEqual(w2.journeys, w.journeys)
        self.assertEqual(w2.world_map.continents, w.world_map.continents)
        self.assertEqual(w2.world_map.sea_lanes, w.world_map.sea_lanes)
        self.assertEqual(
            [t.continent_id for t in w2.world_map.tiles], [t.continent_id for t in w.world_map.tiles]
        )

    def test_web_json_carries_maritime_fields(self) -> None:
        res = SimulationEngine(SimulationConfig(seed=5, years=30, snapshot_interval=10)).run()
        with tempfile.TemporaryDirectory() as d:
            path = export_web_json(res, Path(d) / "w.json")
            data = json.loads(path.read_text(encoding="utf-8"))
        grid = data["metadata"]["biomeGrid"]
        for key in ("continentRows", "continents", "seaLanes"):
            self.assertIn(key, grid)
        for key in ("elevationRows", "landformRows"):
            self.assertEqual(len(grid[key]), grid["height"])
            self.assertTrue(all(len(row) == grid["width"] for row in grid[key]))
        for sn in data["snapshots"]:
            self.assertIn("activeJourneys", sn)
            self.assertIn("factionRelations", sn)


if __name__ == "__main__":
    unittest.main()
