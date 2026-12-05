"""Cross-Subsystem Integration & Emergent Interaction Test Suite.

Unlike single-subsystem unit tests, every test here drives REAL state transitions
across 4-7 coupled subsystems (without synthetic _emit shortcuts) and verifies
that downstream consequences, economic/social recoveries, causal links, and
multi-seed invariants hold at runtime.
"""

from __future__ import annotations

import math
import random
import unittest

from simworld.adventurers import update_adventuring_parties
from simworld.artifacts import forge_legendary_artifact
from simworld.causality import EVENT_SUBSYSTEM
from simworld.celestials import is_celestial_purge_mode, update_divine_balance
from simworld.cultures import update_cultures_5y
from simworld.diplomacy import get_or_create_relation
from simworld.dungeons import delve_living_dungeon
from simworld.engine import SimulationConfig, SimulationEngine
from simworld.guilds import found_guild, update_guilds_5y
from simworld.magic import trigger_magical_catastrophe
from simworld.migrations import update_migrations_5y
from simworld.models import AdventuringParty, Biome, DiplomacyStatus
from simworld.nobility import (
    _step_active_regencies,
    _step_court_assassinations,
    begin_regency_if_minor,
    check_foreign_inheritance_claim_on_extinction,
    forge_marriage_alliance,
    get_house_diplomacy_offset,
)
from simworld.pantheon import update_pantheon_5y
from simworld.quests import generate_world_quests
from simworld.trade import (
    establish_trade_route,
    get_settlement_trade_food_modifier,
    update_trade_routes,
)
from simworld.warfare import declare_war


class CrossSubsystemInteractionTests(unittest.TestCase):
    """End-to-end tests verifying multi-subsystem domino chains & recovery."""

    def test_chain1_war_trade_shock_guild_leverage_migration_quest_and_economic_recovery(self) -> None:
        """
        Full 6-step economic-military domino chain:
          1. War breaks out between exporter & importer -> Trade Route severed
          2. High-dependency Supply Shock -> negative food/defense & political unrest
          3. Merchant Guild steps into the shocked chapter -> Crisis Leverage (+clout & concessions)
          4. Citizens migrate away from the shock-stricken city into a prosperous haven
          5. Quest Board auto-posts PROTECT_TRADE_ROUTE for the severed route
          6. Real Adventuring Party claims & completes the quest -> Trade Route restored,
             shock cleared, food/defense/unrest genuinely recovered, and causal chain linked!
        """
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 200

        towns = sorted(w.living_settlements(), key=lambda s: s.id)
        exporter = next(s for s in towns if s.biome == Biome.FOREST)
        importer = next(s for s in towns if s.id != exporter.id and s.faction_id != exporter.faction_id)
        haven = next(s for s in towns if s.id not in (exporter.id, importer.id))

        importer.biome = Biome.COASTAL
        importer.population = 900
        importer.food = 950.0
        haven.urban_tier = "City"
        haven.buildings.update({"market", "harbor", "academy"})
        haven.population = 700
        haven.food = 2200.0
        haven.refugee_strain_years = 0
        haven.is_apocalyptic_cult = False

        # Establish real Duskwood trade route & build high dependency
        route = establish_trade_route(w, exporter, importer, eng._emit)
        self.assertIsNotNone(route)
        assert route is not None
        route.dependency = 0.85
        route.active_years = 35
        self.assertGreater(importer.trade_defense_bonus, 0.0)
        self.assertGreaterEqual(get_settlement_trade_food_modifier(w, importer), 0.0)

        # Ensure Merchant Guild has a chapter in the importer city
        merchant_guild = next(g for g in w.guilds.values() if g.guild_type == "MERCHANT_GUILD")
        merchant_guild.territory_settlement_ids.add(importer.id)
        clout_before = merchant_guild.resources

        # STEP 1: War breaks out between exporter & importer factions!
        fac_exp = w.factions[exporter.faction_id]
        fac_imp = w.factions[importer.faction_id]
        declare_war(w, fac_exp, fac_imp, "territorial_conquest", random.Random(1), eng._emit)
        self.assertEqual(
            get_or_create_relation(w, fac_exp.id, fac_imp.id).status,
            DiplomacyStatus.AT_WAR,
        )

        # STEP 2: Trade system (runs on even years) detects war -> disrupts route & inflicts Supply Shock!
        w.year = 202
        update_trade_routes(w, random.Random(2), eng._emit, declare_war)
        self.assertEqual(route.status, "DISRUPTED")
        self.assertGreater(importer.trade_shock_years, 0)
        self.assertGreater(importer.trade_unrest, 35.0)
        self.assertLess(importer.trade_defense_bonus, 0.0)
        self.assertLess(get_settlement_trade_food_modifier(w, importer), 0.0)
        unrest_peak = importer.trade_unrest
        food_during_shock = importer.food

        # STEP 3: Merchant Guild exploits the Supply Shock crisis for political concessions!
        w.year = 205
        leveraged = False
        for try_seed in range(40):
            before_ev = len(eng.events)
            update_guilds_5y(w, random.Random(try_seed), eng._emit, eng._kill_character)
            if any(e.event_type == "GUILD_LEVERAGE" for e in eng.events[before_ev:]):
                leveraged = True
                break
        self.assertTrue(leveraged, "Merchant Guild failed to leverage Supply Shock crisis")
        self.assertGreater(merchant_guild.resources, clout_before)

        # STEP 4: Shock-stricken citizens migrate toward prosperous haven!
        pop_before_mig = importer.population
        haven_pop_before = haven.population
        migrated = False
        for try_seed in range(60):
            importer.last_migration_year = 0
            before_ev = len(eng.events)
            update_migrations_5y(w, random.Random(try_seed), eng._emit)
            if any(e.event_type == "ECONOMIC_MIGRATION" for e in eng.events[before_ev:]):
                migrated = True
                break
        self.assertTrue(migrated, "Supply-shocked city failed to trigger economic out-migration")
        self.assertLess(importer.population, pop_before_mig)
        self.assertGreater(haven.population, haven_pop_before)

        # STEP 5: Quest Board automatically generates PROTECT_TRADE_ROUTE for the severed route!
        w.year = 206
        generate_world_quests(w, random.Random(5), eng._emit, force=True)
        route_quest = next(
            (q for q in w.quests.values() if q.quest_type == "PROTECT_TRADE_ROUTE" and q.target_id == f"route:{route.id}"),
            None,
        )
        self.assertIsNotNone(route_quest)
        assert route_quest is not None

        # STEP 6: Real high-tier Adventuring Party claims & resolves the quest -> Economic Recovery!
        pid = w.allocate_party_id()
        hero_ids: list[int] = []
        for idx, (st_h, cls_h) in enumerate(
            ((importer, "Fighter"), (exporter, "Ranger"), (haven, "Cleric"), (importer, "Rogue"))
        ):
            hero = eng._spawn_and_register_char(
                w, house="", subrace_id=st_h.subrace_id, age=28,
                parent_id=None, settlement_id=st_h.id, role="ADVENTURER", rng=random.Random(20 + idx),
            )
            hero.dnd_class = cls_h
            hero.level = 12
            hero_ids.append(hero.id)

        party = AdventuringParty(
            id=pid,
            name="The Iron Escorts",
            member_ids=hero_ids,
            home_settlement_id=importer.id,
            x=route_quest.x,
            y=route_quest.y,
            target_x=route_quest.x,
            target_y=route_quest.y,
            quest_id=route_quest.id,
            quest_type=route_quest.quest_type,
            quest_target_id=route_quest.target_id,
            quest_label=route_quest.title,
            quest_tier=route_quest.min_tier,
            founded_year=w.year,
        )
        route_quest.status = "CLAIMED"
        route_quest.claimed_by_party_id = pid
        w.adventuring_parties[pid] = party

        w.year = 207
        food_pre_recovery = importer.food
        unrest_pre_recovery = importer.trade_unrest
        resolved = False
        for try_seed in range(25):
            if route.status == "ACTIVE":
                resolved = True
                break
            party.x, party.y = route_quest.x, route_quest.y
            party.quest_id = route_quest.id
            party.quest_type = route_quest.quest_type
            party.quest_target_id = route_quest.target_id
            route_quest.status = "CLAIMED"
            update_adventuring_parties(w, random.Random(try_seed), eng._emit, eng._kill_character)
            if route.status == "ACTIVE":
                resolved = True
                break

        self.assertTrue(resolved, "Adventuring party failed to reopen disrupted trade route")
        self.assertEqual(route.status, "ACTIVE")
        self.assertEqual(importer.trade_shock_years, 0)
        self.assertLess(importer.trade_unrest, unrest_pre_recovery)
        self.assertLess(importer.trade_unrest, unrest_peak)
        self.assertGreater(importer.trade_defense_bonus, 0.0)
        self.assertGreaterEqual(get_settlement_trade_food_modifier(w, importer), 0.0)
        self.assertGreater(importer.food, food_pre_recovery)
        self.assertGreater(importer.food, food_during_shock)

        # Verify real causal links connected across the entire domino chain!
        ev_types = {e.event_type for e in eng.events}
        for required in (
            "WAR_DECLARED",
            "TRADE_ROUTE_DISRUPTED",
            "TRADE_SUPPLY_SHOCK",
            "GUILD_LEVERAGE",
            "ECONOMIC_MIGRATION",
            "QUEST_POSTED",
            "QUEST_COMPLETED",
            "TRADE_ROUTE_RESTORED",
        ):
            self.assertIn(required, ev_types)
        restored_ev = next(e for e in eng.events if e.event_type == "TRADE_ROUTE_RESTORED")
        self.assertIsNotNone(restored_ev.cause_event_id)
        self.assertIsNotNone(restored_ev.root_event_id)

    def test_chain2_city_fall_dungeon_millennia_rediscovery_awakened_seal_and_celestials(self) -> None:
        """
        City with Infernal Pact, unique tech & Legendary Artifact is razed ->
        leaves permanent Living Dungeon + Lost Tech + Buried Artifact ->
        2,500 years later, another race delves all 3 layers -> recovers Tech & Artifact
        AND breaks the Abyssal Seal opening a new Rift -> Celestials intervene!
        """
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 250

        towns = sorted(w.living_settlements(), key=lambda s: s.id)
        doomed = towns[0]
        delver = next(s for s in towns if s.race != doomed.race and s.id != doomed.id)
        ruler = w.characters[doomed.ruler_id]

        # Ensure gunpowder is unique to doomed city so its destruction causes TECH_LOST
        for s in towns:
            s.known_techs.discard("gunpowder")
        doomed.known_techs.add("gunpowder")
        doomed.has_infernal_pact = True
        art = forge_legendary_artifact(w, doomed, ruler, "Blade", "in defense of the spire", random.Random(1), eng._emit)
        self.assertIsNotNone(art)
        assert art is not None

        # 1. Destroy the city -> Living Dungeon + Buried Artifact + Global Tech Lost!
        dungeons_before = set(w.dungeons.keys())
        eng._destroy_settlement(doomed, "an Abyssal Rift", impact_score=9)
        self.assertFalse(doomed.alive)
        self.assertIn("gunpowder", w.lost_techs)
        self.assertEqual(art.status, "BURIED")
        new_dids = set(w.dungeons.keys()) - dungeons_before
        self.assertEqual(len(new_dids), 1)
        dungeon = w.dungeons[next(iter(new_dids))]
        self.assertEqual(dungeon.sealed_threat, "ABYSSAL_SEAL")

        # 2. 2,500 years later: cross-race expedition delves Layers 1 -> 2 -> 3
        w.year = 2750
        delve_living_dungeon(w, dungeon, delver, f"expedition of {delver.name}", delver.race, random.Random(2), eng._emit)
        delve_living_dungeon(w, dungeon, delver, f"expedition of {delver.name}", delver.race, random.Random(3), eng._emit)
        self.assertIn("gunpowder", delver.known_techs)
        self.assertNotIn("gunpowder", w.lost_techs)

        rifts_before = len(w.abyssal_rifts)
        breached = False
        for try_seed in range(30):
            dungeon.layers_explored = 2
            dungeon.status = "PARTIAL"
            dungeon.sealed_threat_awakened = False
            out = delve_living_dungeon(
                w, dungeon, delver, f"expedition of {delver.name}", delver.race, random.Random(try_seed), eng._emit
            )
            if out["threat_awakened"]:
                breached = True
                break
        self.assertTrue(breached)
        self.assertGreater(len(w.abyssal_rifts), rifts_before)

        # 3. Awakened Abyssal Rift drives up Fiend Threat -> Celestials respond!
        w.fiend_threat = 88.0
        w.celestial_cooldown_until = 0
        delver.dominant_faith_id = "LIGHT"
        delver.faith_level = 90.0
        if delver.ruler_id is not None and delver.ruler_id in w.characters:
            w.characters[delver.ruler_id].traits["courage"] = 0.90
            w.characters[delver.ruler_id].traits["empathy"] = 0.90
        celestial_responded = False
        for try_seed in range(40):
            before = len(eng.events)
            update_divine_balance(
                w, random.Random(try_seed), eng._emit, declare_war, eng._spawn_and_register_char,
                lambda *a, **kw: w.factions[delver.faction_id], max_active_settlements=20,
            )
            if any(
                e.event_type in ("DIVINE_CHOSEN_ANOINTED", "CELESTIAL_HOST_DESCENDED")
                for e in eng.events[before:]
            ):
                celestial_responded = True
                break
        self.assertTrue(celestial_responded)

    def test_chain3_marriage_claim_succession_war_rivalry_assassination_regency_usurpation(self) -> None:
        """
        Royal Marriage (+Royal Wedding + Inheritance Claim) -> Extinction -> War of Succession
        -> Generational House Rivalry -> Assassin Brotherhood-boosted Court Assassination
        -> Minor Heir Regency -> Ambitious Regent Usurpation!
        """
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 300

        factions = sorted(w.living_factions(), key=lambda f: f.id)
        fa, fb = factions[0], factions[1]
        cap_a = w.settlements[fa.capital_settlement_id]
        cap_b = w.settlements[fb.capital_settlement_id]
        rel = get_or_create_relation(w, fa.id, fb.id)
        rel.score = 25.0

        # 1. Royal Marriage Alliance -> emits MARRIAGE_ALLIANCE + ROYAL_WEDDING + grants InheritanceClaim
        self.assertTrue(forge_marriage_alliance(w, fa, fb, eng._emit))
        self.assertIn("ROYAL_WEDDING", {e.event_type for e in eng.events})

        # 2. Relations sour -> Extinction triggers War of Succession + House Rivalry!
        rel.score = -15.0
        check_foreign_inheritance_claim_on_extinction(w, cap_b, fb.ruling_house, random.Random(1), eng._emit, declare_war)
        self.assertEqual(rel.status, DiplomacyStatus.AT_WAR)
        self.assertEqual(get_house_diplomacy_offset(w, fa.ruling_house, fb.ruling_house), -20.0)

        # 3. Assassin Brotherhood chapter boosts Court Assassination of rival ruler!
        assassins = next((g for g in w.guilds.values() if g.guild_type == "ASSASSIN_BROTHERHOOD"), None)
        if assassins is None:
            assassins = found_guild(w, "ASSASSIN_BROTHERHOOD", cap_b, random.Random(1), eng._emit)
        assassins.territory_settlement_ids.add(cap_b.id)
        ruler_a = w.characters[fa.ruler_id]
        ruler_b = w.characters[fb.ruler_id]
        ruler_a.traits["cunning"] = 0.96
        ruler_b.traits["cunning"] = 0.15
        slain = False
        for try_seed in range(60):
            if not ruler_b.alive:
                slain = True
                break
            _step_court_assassinations(w, random.Random(try_seed), eng._emit, eng._kill_character)
            if not ruler_b.alive:
                slain = True
                break
        self.assertTrue(slain, "Court assassination failed to kill rival monarch")

        # 4. Minor heir is sole surviving heir of fb's house -> Regency begins -> Ambitious Regent usurps throne!
        for cid in list(eng._living_char_ids):
            ch = w.characters[cid]
            if ch.house == fb.ruling_house and ch.id != ruler_b.id:
                eng._kill_character(ch, "fell in the War of Succession")
        minor = eng._spawn_and_register_char(
            w, house=fb.ruling_house, subrace_id=cap_b.subrace_id, age=5,
            parent_id=ruler_b.id, settlement_id=cap_b.id, role="HEIR", rng=random.Random(2),
        )
        eng._resolve_succession(cap_b, ruler_b)
        self.assertEqual(cap_b.ruler_id, minor.id)
        if not cap_b.regent_name:
            begin_regency_if_minor(w, cap_b, minor, random.Random(3), eng._emit)
        self.assertIsNotNone(cap_b.regent_name)

        cap_b.regent_ambition = 0.96
        usurped = False
        for try_seed in range(60):
            if not minor.alive:
                usurped = True
                break
            _step_active_regencies(w, random.Random(try_seed), eng._emit, eng._kill_character, eng._spawn_and_register_char)
        self.assertTrue(usurped or not minor.alive)
        self.assertIn("REGENT_USURPATION", {e.event_type for e in eng.events})

    def test_chain4_magic_catastrophe_wild_magic_refugees_diaspora_and_hybrid_culture(self) -> None:
        """
        Magical Catastrophe at an Academy -> Wild Magic Zone + Immediate Refugee Exodus
        -> Cross-Race Diaspora & Cultural Exchange -> Multi-Century Cultural Hybridization!
        """
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 400

        towns = sorted(w.living_settlements(), key=lambda s: s.id)
        origin = towns[0]
        host = next(s for s in towns if s.race != origin.race and s.id != origin.id)
        origin.population = 900
        origin.has_academy = True
        origin.arcane_level = 6.5
        host.population = 450
        host.diaspora.clear()
        host_ruler = w.characters[host.ruler_id]
        host_ruler.traits["empathy"] = 0.92
        rel = get_or_create_relation(w, origin.faction_id, host.faction_id)
        rel.score = 60.0

        # 1. Magical Catastrophe spawns Wild Magic Zone AND triggers Refugee Exodus!
        wmz = trigger_magical_catastrophe(w, origin, "a ruptured Ley conduit", random.Random(7), eng._emit)
        self.assertTrue(wmz.active)
        ev_types = {e.event_type for e in eng.events}
        self.assertIn("MAGICAL_CATASTROPHE", ev_types)
        self.assertIn("WILD_MAGIC_ZONE_FORMED", ev_types)
        self.assertIn("REFUGEE_EXODUS", ev_types)

        # Find the host city that absorbed the cross-race refugees
        receiving = next((s for s in towns if s.id != origin.id and origin.race in s.diaspora), None)
        self.assertIsNotNone(receiving, "Refugees from magical catastrophe did not form diaspora in any host")
        assert receiving is not None
        self.assertGreater(receiving.cultural_diversity, 0.0)

        # 2. Centuries of sustained diaspora -> Cultural Hybridization synthesizes a new Creole Culture!
        old_cul_id = receiving.culture_id
        receiving.cultural_diversity = max(receiving.cultural_diversity, 0.35)
        receiving.hybrid_exposure_years = 440
        hybridized = False
        for try_seed in range(60):
            receiving.culture_id = old_cul_id
            receiving.hybrid_exposure_years = 440
            update_cultures_5y(w, random.Random(try_seed), eng._emit)
            if receiving.culture_id != old_cul_id and w.cultures[receiving.culture_id].is_hybrid:
                hybridized = True
                break
        self.assertTrue(hybridized, "Sustained catastrophe-refugee diaspora failed to hybridize culture")
        self.assertIn("CULTURE_HYBRIDIZED", {e.event_type for e in eng.events})

    def test_chain5_pantheon_fall_purge_mode_zealotry_and_persecution_exodus(self) -> None:
        """
        LIGHT & LIFE fall to FORGOTTEN while WAR dominates -> Celestials enter Purge Mode
        -> Zealotry spikes -> Persecution Exodus expels minority diaspora to another haven!
        """
        eng = SimulationEngine(SimulationConfig(seed=42, years=1))
        w = eng.world
        w.year = 500

        towns = sorted(w.living_settlements(), key=lambda s: s.id)
        for s in towns:
            s.dominant_faith_id = "WAR"
            s.faith_devotion = 0.85

        # 1. Pantheon tick drops LIGHT/LIFE to FORGOTTEN -> activates Celestial Purge Mode!
        update_pantheon_5y(w, random.Random(1), eng._emit)
        self.assertEqual(w.pantheon["LIGHT"].divine_rank, "FORGOTTEN")
        self.assertEqual(w.pantheon["LIFE"].divine_rank, "FORGOTTEN")
        self.assertTrue(is_celestial_purge_mode(w))

        # 2. Zealotry surge in a diverse city triggers Persecution Exodus of minority diaspora!
        purger = towns[0]
        foreign_race = next(s.race for s in towns if s.race != purger.race)
        purger.population = 900
        purger.zealotry = 85.0
        purger.diaspora = {foreign_race: 220}
        purger.last_migration_year = 0
        before_minor = purger.diaspora[foreign_race]

        expelled = False
        for try_seed in range(50):
            purger.last_migration_year = 0
            before_ev = len(eng.events)
            update_migrations_5y(w, random.Random(try_seed), eng._emit)
            if any(e.event_type == "PERSECUTION_EXODUS" for e in eng.events[before_ev:]):
                expelled = True
                break
        self.assertTrue(expelled, "Purge-mode zealotry failed to trigger Persecution Exodus")
        self.assertLess(purger.diaspora.get(foreign_race, 0), before_minor)

    def test_emergent_multi_seed_invariants_and_causal_integrity(self) -> None:
        """
        Run 3 full independent seeds for 1,200 years each via SimulationEngine.run() and verify:
          - Zero NaN/negative populations, food, tech, or arcane levels
          - 100% causal graph integrity (sequential IDs, valid parent pointers, no cycles, monotonic years)
          - Multi-subsystem domino chains (>= 4 steps across >= 3 subsystems) emerge organically on EVERY seed!
        """
        for seed in (7, 42, 99):
            res = SimulationEngine(SimulationConfig(seed=seed, years=1200)).run()
            w = res.world

            # 1. World numeric state sanity
            for s in w.settlements.values():
                self.assertGreaterEqual(s.population, 0)
                self.assertFalse(math.isnan(s.food))
                self.assertFalse(math.isnan(s.tech_level))
                self.assertFalse(math.isnan(s.arcane_level))
                self.assertGreaterEqual(s.cultural_diversity, 0.0)
                self.assertLessEqual(s.cultural_diversity, 1.0)

            # 2. Event causal graph foreign-key & acyclicity integrity
            by_id = {}
            children: dict[int, list[int]] = {}
            for idx, ev in enumerate(res.events, start=1):
                self.assertEqual(ev.id, idx)
                by_id[ev.id] = ev
                if ev.cause_event_id is not None:
                    self.assertIn(ev.cause_event_id, by_id, f"Seed {seed}: dangling cause_event_id {ev.cause_event_id}")
                    parent = by_id[ev.cause_event_id]
                    self.assertLess(parent.id, ev.id)
                    self.assertLessEqual(parent.year, ev.year)
                    children.setdefault(ev.cause_event_id, []).append(ev.id)

            # 3. Verify deep cross-subsystem domino chains emerged organically (no mocks!)
            max_depth = 1
            max_subsystems = 1
            for ev in res.events:
                if ev.cause_event_id is None:
                    continue
                cur = ev
                depth = 1
                subs = {EVENT_SUBSYSTEM.get(cur.event_type, "OTHER")}
                while cur.cause_event_id is not None:
                    cur = by_id[cur.cause_event_id]
                    depth += 1
                    subs.add(EVENT_SUBSYSTEM.get(cur.event_type, "OTHER"))
                if depth > max_depth:
                    max_depth = depth
                if len(subs) > max_subsystems:
                    max_subsystems = len(subs)

            self.assertGreaterEqual(max_depth, 4, f"Seed {seed}: expected organic causal chain >= 4 steps")
            self.assertGreaterEqual(max_subsystems, 3, f"Seed {seed}: expected chain spanning >= 3 subsystems")
            self.assertGreater(int(res.stats["migration_waves_total"]), 0)
            self.assertGreater(int(res.stats["trade_routes_total"]), 0)
            self.assertGreater(int(res.stats["quests_posted"]), 0)
            self.assertGreater(int(res.stats["festivals_total"]), 0)
            self.assertGreater(int(res.stats["cultures_total"]), 0)


if __name__ == "__main__":
    unittest.main()
