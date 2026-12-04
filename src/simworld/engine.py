"""Headless, deterministic, 4-phase yearly tick simulation engine."""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass, field

from simworld.ai import choose_ruler_action
from simworld.models import (
    Biome,
    Character,
    EventLog,
    Region,
    Settlement,
    SettlementSnapshot,
    World,
    YearlySnapshot,
)
from simworld.worldgen import (
    clamp,
    create_initial_world,
    generate_house_name,
    generate_person_name,
    inherit_traits,
    random_traits,
)


@dataclass
class SimulationConfig:
    seed: int = 42
    years: int = 10_000
    snapshot_interval: int = 10
    max_active_settlements: int = 16


@dataclass
class SimulationResult:
    world: World
    events: list[EventLog]
    snapshots: list[YearlySnapshot]
    settlement_snapshots: list[SettlementSnapshot]
    elapsed_seconds: float
    years_simulated: int
    outcome: str  # "SURVIVED" or "EXTINCTION"
    stats: dict[str, int | float | str] = field(default_factory=dict)


class SimulationEngine:
    """Runs the 4-phase yearly tick pipeline deterministically without UI dependencies."""

    def __init__(self, config: SimulationConfig) -> None:
        self.config = config
        self.rng = random.Random(config.seed)
        self.world = create_initial_world(config.seed, self.rng)
        self.events: list[EventLog] = []
        self.snapshots: list[YearlySnapshot] = []
        self.settlement_snapshots: list[SettlementSnapshot] = []
        self._existing_houses: set[str] = set(self.world.house_founding_years.keys())
        self._dragonbond_attempts: int = 0
        self._dragonbond_forged_count: int = 0
        self._dragonbond_lost_count: int = 0
        self._migrations_triggered: int = 0
        self._wars_fought: int = 0
        self._expeditions_launched: int = 0
        self._settlements_razed: int = 0
        self._peak_population: int = 100
        self._peak_population_year: int = 1
        # Fast O(living) indices so 10,000-year runs stay constant-time per tick
        self._living_char_ids: set[int] = {
            cid for cid, c in self.world.characters.items() if c.alive
        }
        self._active_houses: set[str] = set(self.world.house_founding_years.keys())
        # Per-settlement cooldowns (settlement_id -> next allowed year)
        self._expedition_cd: dict[int, int] = {}
        self._bond_cd: dict[int, int] = {}
        self._war_cd: dict[int, int] = {}

    def _emit(
        self,
        event_type: str,
        impact_score: int,
        summary: str,
        actor_ids: list[int] | None = None,
        settlement_id: int | None = None,
    ) -> None:
        self.events.append(
            EventLog(
                year=self.world.year,
                event_type=event_type,
                impact_score=max(1, min(10, impact_score)),
                actor_ids=actor_ids or [],
                settlement_id=settlement_id,
                summary=summary,
            )
        )

    def run(self) -> SimulationResult:
        """Execute the full simulation up to config.years or early continent extinction."""
        t0 = time.perf_counter()

        # Log Year 1 shipwreck landing
        self.world.year = 1
        first_settlement = self.world.settlements[1]
        founder = self.world.characters[first_settlement.ruler_id]
        self._emit(
            event_type="LANDING_FOUNDED",
            impact_score=9,
            actor_ids=[founder.id],
            settlement_id=first_settlement.id,
            summary=(
                f"100 shipwreck survivors led by {founder.name} of House {founder.house} "
                f"founded {first_settlement.name} along the uncharted western coast."
            ),
        )
        self._record_snapshot(migration_year=False)

        for year in range(1, self.config.years + 1):
            self.world.year = year
            migration_year = self._tick_year()

            total_pop = self.world.total_population()
            if total_pop > self._peak_population:
                self._peak_population = total_pop
                self._peak_population_year = year

            if (
                year % self.config.snapshot_interval == 0
                or migration_year
                or self.world.extinct
                or year == self.config.years
            ):
                if not self.snapshots or self.snapshots[-1].year != year:
                    self._record_snapshot(migration_year=migration_year)

            if self.world.extinct:
                break

        elapsed = time.perf_counter() - t0
        outcome = "EXTINCTION" if self.world.extinct else "SURVIVED"
        living = self.world.living_settlements()
        final_pop = self.world.total_population()
        avg_tech = round(sum(s.tech_level for s in living) / len(living), 2) if living else 0.0

        stats: dict[str, int | float | str] = {
            "seed": self.config.seed,
            "outcome": outcome,
            "years_simulated": self.world.year,
            "final_population": final_pop,
            "peak_population": self._peak_population,
            "peak_population_year": self._peak_population_year,
            "active_settlements": len(living),
            "total_settlements_founded": len(self.world.settlements),
            "settlements_razed": self._settlements_razed,
            "discovered_regions": sum(1 for r in self.world.regions.values() if r.discovered),
            "avg_tech_level": avg_tech,
            "migrations_triggered": self._migrations_triggered,
            "dragonbond_attempts": self._dragonbond_attempts,
            "dragonbond_forged": self._dragonbond_forged_count,
            "dragonbond_lost": self._dragonbond_lost_count,
            "active_dragonbond_houses": len(self.world.dragonbond_houses),
            "total_houses": len(self.world.house_founding_years),
            "total_characters": len(self.world.characters),
            "expeditions_launched": self._expeditions_launched,
            "wars_fought": self._wars_fought,
            "total_events": len(self.events),
            "major_events": sum(1 for e in self.events if e.impact_score >= 7),
            "elapsed_seconds": round(elapsed, 4),
        }

        return SimulationResult(
            world=self.world,
            events=self.events,
            snapshots=self.snapshots,
            settlement_snapshots=self.settlement_snapshots,
            elapsed_seconds=elapsed,
            years_simulated=self.world.year,
            outcome=outcome,
            stats=stats,
        )

    def _record_snapshot(self, migration_year: bool) -> None:
        living = self.world.living_settlements()
        total_pop = sum(s.population for s in living)
        avg_tech = round(sum(s.tech_level for s in living) / len(living), 3) if living else 0.0
        total_food = round(sum(s.food for s in living), 1)
        self.snapshots.append(
            YearlySnapshot(
                year=self.world.year,
                total_population=total_pop,
                active_settlements=len(living),
                avg_tech_level=avg_tech,
                dragonbond_houses=len(self.world.dragonbond_houses),
                total_food=total_food,
                dragon_population=self.world.dragon_population,
                migration_year=migration_year,
            )
        )
        # Capture per-settlement states (active + recently razed within 80y so ruins fade naturally)
        yr = self.world.year
        for s in self.world.settlements.values():
            if not s.alive and (s.destroyed_year is None or yr - s.destroyed_year > 80):
                continue
            ruler = self.world.characters.get(s.ruler_id) if s.ruler_id else None
            house = ruler.house if ruler else "Unclaimed"
            ruler_name = ruler.name if ruler else "None"
            self.settlement_snapshots.append(
                SettlementSnapshot(
                    year=yr,
                    settlement_id=s.id,
                    name=s.name,
                    x=s.x,
                    y=s.y,
                    population=s.population if s.alive else 0,
                    house=house,
                    ruler_name=ruler_name,
                    tech_level=round(s.tech_level, 2),
                    biome=s.biome.value,
                    is_danger_zone=s.is_danger_zone,
                    dragon_shielded=self.world.settlement_is_dragon_shielded(s) if s.alive else False,
                    status="active" if s.alive else "destroyed",
                )
            )

    def _tick_year(self) -> bool:
        """Run the strict 4-phase yearly tick pipeline."""
        # Phase 1: Population, food, and economy
        self._phase_economy_and_population()

        # Phase 2: Global rules / periodic threats
        migration_year = self._phase_global_threats()
        if self._check_continent_extinction():
            return migration_year

        # Phase 3: Trait-based ruler AI (Utility Scoring)
        self._phase_ruler_ai()
        if self._check_continent_extinction():
            return migration_year

        # Phase 4: Aging, death, succession, and lineage lifecycle
        self._phase_aging_and_succession()
        self._check_continent_extinction()
        return migration_year

    # ------------------------------------------------------------------
    # PHASE 1: Population, Food, and Economy
    # ------------------------------------------------------------------
    def _phase_economy_and_population(self) -> None:
        year = self.world.year
        # Ash Winter Blight lasts 4 harsh years every 210 years
        blight_phase = year % 210
        blight_active = (year >= 210) and (0 <= blight_phase <= 3)
        harvest_mod = 0.48 if blight_active else 1.0

        if year >= 210 and blight_phase == 0 and self.world.living_settlements():
            self._emit(
                event_type="ASH_WINTER_BLIGHT",
                impact_score=7,
                summary=(
                    f"Volcanic ash clouds darkened the sky in year {year}, triggering a 4-year Ash Winter "
                    f"that devastated harvests across the continent."
                ),
            )

        for s in self.world.living_settlements():
            region = self.world.regions[s.region_id]
            ruler = self.world.characters.get(s.ruler_id) if s.ruler_id else None
            empathy_bonus = 0.05 * ruler.trait("empathy") if (ruler and ruler.alive) else 0.0
            ally_bonus = min(0.12, 0.03 * sum(1 for aid in s.allies if self.world.settlements[aid].alive))

            # Food production & consumption
            yield_per_capita = (
                0.86
                + 0.17 * region.fertility
                + 0.025 * min(s.tech_level, 8.0)
                + empathy_bonus
                + ally_bonus
            ) * harvest_mod * self.rng.uniform(0.90, 1.10)

            produced = s.population * yield_per_capita
            consumed = s.population * 1.0
            s.food = max(0.0, s.food + produced - consumed)

            # Cap grain storage to realistic reserves (up to 3 years of supply)
            max_food = max(350.0, s.population * 3.0)
            if s.food > max_food:
                s.food = max_food

            # Carrying capacity scales with biome & arcane tech
            cap = int(region.carrying_capacity * (1.0 + 0.30 * s.tech_level))
            food_ratio = s.food / max(s.population, 1)

            if food_ratio >= 0.45:
                # Logistic growth when fed
                headroom = max(0.0, 1.0 - (s.population / max(cap, 1)))
                growth_rate = (0.010 + 0.020 * headroom + 0.004 * empathy_bonus) * self.rng.uniform(0.85, 1.15)
                delta = max(1, int(s.population * growth_rate)) if headroom > 0.02 else 0
                s.population = min(cap, s.population + delta)
            else:
                # Famine mortality & arcane knowledge erosion during dark times
                severity = 0.18 + 0.24 * (1.0 - food_ratio / 0.45)
                losses = max(5, int(s.population * severity * self.rng.uniform(0.8, 1.25)))
                s.population = max(0, s.population - losses)
                s.tech_level = round(max(1.0, s.tech_level - 0.12), 3)
                if losses >= 60 or s.population < 25:
                    self._emit(
                        event_type="FAMINE",
                        impact_score=7 if s.population < 40 or losses >= 400 else 5,
                        actor_ids=[s.ruler_id] if s.ruler_id else [],
                        settlement_id=s.id,
                        summary=(
                            f"Severe famine struck {s.name}, claiming {losses:,} lives "
                            f"(population fell to {s.population:,})."
                        ),
                    )
                if s.population < 20:
                    self._destroy_settlement(s, "starvation and abandonment", impact_score=8)
                    continue

            # Gentle wear on fortification & slight generational knowledge drift
            s.fortification = max(0.0, round(s.fortification - 0.011, 4))
            if s.tech_level > 2.5 and self.rng.random() < 0.03:
                s.tech_level = round(max(1.0, s.tech_level - 0.05), 3)

    # ------------------------------------------------------------------
    # PHASE 2: Global Rules & Periodic Threats
    # ------------------------------------------------------------------
    def _phase_global_threats(self) -> bool:
        year = self.world.year
        # Update GlobalThreat timers & wild dragon brood population
        for threat in self.world.global_threats:
            if year >= threat.next_trigger_year:
                threat.next_trigger_year += threat.interval_years

        bonded_count = len(self.world.dragonbond_houses)
        cycle_pos = year % 60
        if bonded_count > 0:
            # Dragonbound riders actively patrol and cull wild wyrm broods
            drift = -self.rng.randint(0, 2) if self.world.dragon_population > 16 else self.rng.randint(0, 1)
            target_cap = 48
        else:
            # Unchecked broods multiply leading toward each 60-year migration & 300-year surge
            surge_pressure = 2 if (cycle_pos >= 45 or (year % 300 >= 270)) else 1
            drift = self.rng.randint(-1, surge_pressure)
            target_cap = 135
        self.world.dragon_population = max(12, min(target_cap, self.world.dragon_population + drift))

        if year % 60 != 0:
            return False

        # Migration year spikes wild dragon presence across the corridor
        self.world.dragon_population = min(160, self.world.dragon_population + (8 if bonded_count > 0 else 22))

        self._migrations_triggered += 1
        # Every 300 years, if NO Dragonbond House exists to hold the eastern ridge, an Elder Wyrm Surge spills west!
        elder_surge = (year % 300 == 0) and (len(self.world.dragonbond_houses) == 0)
        targets = (
            list(self.world.living_settlements())
            if elder_surge
            else [s for s in self.world.living_settlements() if s.is_danger_zone]
        )

        if elder_surge and targets:
            self._emit(
                event_type="ELDER_WYRM_SURGE",
                impact_score=9,
                summary=(
                    f"With no Dragonbound bloodline guarding the eastern peaks in year {year}, "
                    f"an Elder Wyrm Surge spilled across the entire continent!"
                ),
            )

        if not targets:
            self._emit(
                event_type="DRAGON_MIGRATION",
                impact_score=5,
                summary=(
                    f"The Great Dragon Migration swept across the eastern Ash Corridor in year {year}, "
                    f"finding no settled towns in its fiery path."
                ),
            )
            return True

        warded = 0
        scorched = 0
        razed = 0
        for s in targets:
            ruler = self.world.characters.get(s.ruler_id) if s.ruler_id else None
            if self.world.settlement_is_dragon_shielded(s) and ruler:
                warded += 1
                s.tech_level = round(min(10.0, s.tech_level + 0.05), 3)
                self._emit(
                    event_type="DRAGON_MIGRATION_WARDED",
                    impact_score=8,
                    actor_ids=[ruler.id],
                    settlement_id=s.id,
                    summary=(
                        f"House {ruler.house} called upon its Dragonbond under {ruler.name}, "
                        f"turning the Great Dragon Migration away from {s.name} unscathed."
                    ),
                )
                continue

            # Unshielded settlement takes severe dragonfire damage
            in_corridor = s.is_danger_zone
            base_intensity = 0.78 if in_corridor else 0.46
            protection = clamp(s.fortification * 0.60 + min(s.tech_level, 8.0) * 0.025, 0.0, 0.72)
            burn_fraction = clamp((base_intensity - 0.55 * protection) * self.rng.uniform(0.85, 1.25), 0.14, 0.95)
            casualties = max(12, int(s.population * burn_fraction))
            s.population = max(0, s.population - casualties)
            s.food = round(s.food * (0.25 + 0.40 * protection), 1)
            s.fortification = round(max(0.0, s.fortification - 0.45), 3)
            # Burned libraries/archives cause arcane regression
            s.tech_level = round(max(1.0, s.tech_level - (0.55 * (1.0 - protection))), 3)

            raze_prob = (0.55 * (1.0 - protection)) if in_corridor else (0.18 * (1.0 - protection))
            if s.population < 45 or (s.fortification < 0.25 and self.rng.random() < raze_prob):
                razed += 1
                cause_label = "the Elder Wyrm Surge" if elder_surge and not in_corridor else "the Great Dragon Migration"
                self._destroy_settlement(s, cause_label, impact_score=9)
            else:
                scorched += 1
                ruler_died = False
                if ruler and ruler.alive and self.rng.random() < (0.45 * (1.0 - protection)):
                    self._kill_character(ruler, "scorched during the Great Dragon Migration")
                    ruler_died = True
                self._emit(
                    event_type="DRAGON_MIGRATION_BURN",
                    impact_score=8 if ruler_died or casualties >= 350 else 7,
                    actor_ids=[ruler.id] if ruler else [],
                    settlement_id=s.id,
                    summary=(
                        f"Migrating dragons scorched {s.name}, killing {casualties:,} people"
                        + (f" including ruler {ruler.name} of House {ruler.house}." if ruler_died and ruler else ".")
                    ),
                )

        self._emit(
            event_type="DRAGON_MIGRATION",
            impact_score=8 if razed > 0 or elder_surge else 6,
            summary=(
                f"Year {year} Great Dragon Migration ended: {warded} shielded by Dragonbonds, "
                f"{scorched} burned, {razed} razed to ashes."
            ),
        )
        return True

    # ------------------------------------------------------------------
    # PHASE 3: Trait-Based Ruler AI (Utility Scoring)
    # ------------------------------------------------------------------
    def _phase_ruler_ai(self) -> None:
        # Iterate over snapshot list since new settlements may be founded during this phase
        for s in list(self.world.living_settlements()):
            if not s.alive:
                continue
            ruler = self.world.characters.get(s.ruler_id) if s.ruler_id else None
            if not ruler or not ruler.alive:
                continue

            action, _ = choose_ruler_action(
                self.world,
                s,
                ruler,
                self.rng,
                max_active_settlements=self.config.max_active_settlements,
            )
            s.last_action = action

            if action == "FARM_STOCKPILE":
                self._act_farm_stockpile(s, ruler)
            elif action == "RESEARCH_ARCANE":
                self._act_research_arcane(s, ruler)
            elif action == "FORTIFY_SHELTER":
                self._act_fortify(s, ruler)
            elif action == "EVACUATE_RELOCATE":
                self._act_evacuate(s, ruler)
            elif action == "LAUNCH_EXPEDITION":
                self._act_expedition(s, ruler)
            elif action == "ATTEMPT_DRAGON_BOND":
                self._act_attempt_dragon_bond(s, ruler)
            elif action == "DIPLOMACY_TRADE":
                self._act_diplomacy(s, ruler)
            elif action == "RAID_CONQUER":
                self._act_raid_conquer(s, ruler)

    def _act_farm_stockpile(self, s: Settlement, ruler: Character) -> None:
        region = self.world.regions[s.region_id]
        bonus_food = s.population * (0.28 + 0.20 * region.fertility + 0.15 * ruler.trait("caution"))
        s.food = min(max(400.0, s.population * 4.0), s.food + bonus_food)

    def _act_research_arcane(self, s: Settlement, ruler: Character) -> None:
        region = self.world.regions[s.region_id]
        gain = (0.008 + 0.012 * ruler.trait("curiosity") + 0.008 * ruler.trait("cunning")) * region.relic_richness
        prev_tier = int(s.tech_level)
        s.tech_level = round(min(10.0, s.tech_level + gain), 3)
        new_tier = int(s.tech_level)

        if new_tier > prev_tier:
            s.relics += 1
            impact = 7 if new_tier in (3, 5, 7, 9) else 5
            self._emit(
                event_type="ARCANE_BREAKTHROUGH",
                impact_score=impact,
                actor_ids=[ruler.id],
                settlement_id=s.id,
                summary=(
                    f"Under {ruler.name} of House {ruler.house}, scholars in {s.name} unlocked "
                    f"Arcane Tier {new_tier} lore from the {s.biome.value}."
                ),
            )

    def _act_fortify(self, s: Settlement, ruler: Character) -> None:
        prev = s.fortification
        gain = 0.10 + 0.08 * ruler.trait("caution") + 0.012 * s.tech_level
        s.fortification = round(min(1.0, s.fortification + gain), 3)
        if prev < 0.75 <= s.fortification:
            self._emit(
                event_type="FORTRESS_COMPLETED",
                impact_score=6,
                actor_ids=[ruler.id],
                settlement_id=s.id,
                summary=(
                    f"{ruler.name} of House {ruler.house} completed dragon-fire vaults in {s.name}, "
                    f"fortifying the town against future migrations."
                ),
            )

    def _act_evacuate(self, s: Settlement, ruler: Character) -> None:
        safe_targets = [r for r in self.world.regions.values() if r.settled_by is None and not r.is_danger_zone]
        if not safe_targets:
            self._act_fortify(s, ruler)
            return

        dest = min(safe_targets, key=lambda r: math.hypot(r.x - s.x, r.y - s.y))
        old_region = self.world.regions[s.region_id]
        old_region.settled_by = None

        dest.discovered = True
        dest.settled_by = s.id
        old_name = s.name
        s.region_id = dest.id
        s.name = dest.name
        s.x = dest.x
        s.y = dest.y
        s.biome = dest.biome
        s.is_danger_zone = dest.is_danger_zone
        s.fortification = round(s.fortification * 0.25, 3)
        s.population = max(25, int(s.population * 0.86))

        self._emit(
            event_type="SETTLEMENT_EVACUATED",
            impact_score=7,
            actor_ids=[ruler.id],
            settlement_id=s.id,
            summary=(
                f"Fearing the imminent Dragon Migration, cautious ruler {ruler.name} (House {ruler.house}) "
                f"evacuated {old_name} and resettled {s.population} survivors at {dest.name}."
            ),
        )

    def _act_expedition(self, s: Settlement, ruler: Character) -> None:
        if self.world.year < self._expedition_cd.get(s.id, 0):
            self._act_research_arcane(s, ruler)
            return
        self._expedition_cd[s.id] = self.world.year + 8

        unsettled = [r for r in self.world.regions.values() if r.settled_by is None]
        if not unsettled:
            self._act_research_arcane(s, ruler)
            return

        # Bold/curious rulers reach further east into danger biomes; cautious ones prefer nearer/safer sites
        def target_weight(r: Region) -> float:
            dist = math.hypot(r.x - s.x, r.y - s.y)
            danger_pref = (
                (ruler.trait("courage") + ruler.trait("curiosity") - ruler.trait("caution"))
                if r.is_danger_zone
                else 0.35
            )
            return max(0.05, (1.2 / (1.0 + dist / 30.0)) + 0.45 * danger_pref + 0.25 * r.relic_richness)

        weights = [target_weight(r) for r in unsettled]
        target = self.rng.choices(unsettled, weights=weights, k=1)[0]
        target.discovered = True
        self._expeditions_launched += 1

        # Expedition risk
        hazard = 0.26 if target.is_danger_zone else 0.08
        hazard *= clamp(1.15 - 0.45 * ruler.trait("cunning") - 0.04 * s.tech_level, 0.35, 1.2)
        if self.rng.random() < hazard:
            lost = max(10, int(s.population * 0.08))
            s.population = max(20, s.population - lost)
            self._emit(
                event_type="EXPEDITION_LOST",
                impact_score=5 if not target.is_danger_zone else 6,
                actor_ids=[ruler.id],
                settlement_id=s.id,
                summary=(
                    f"An expedition from {s.name} into {target.name} ({target.biome.value}) "
                    f"met disaster, losing {lost} explorers."
                ),
            )
            return

        # Decide whether to colonize or return with relics
        active_count = len(self.world.living_settlements())
        if active_count < self.config.max_active_settlements and s.population >= 150:
            settlers = max(55, min(140, int(s.population * 0.28)))
            s.population -= settlers
            food_share = min(s.food * 0.30, settlers * 2.2)
            s.food = max(0.0, s.food - food_share)

            new_sid = self.world.allocate_settlement_id()
            # Either a cadet heir of the ruler's house or a new explorer dynasty leads the colony
            if self.rng.random() < 0.65:
                col_house = ruler.house
                parent_id = ruler.id
                col_traits = inherit_traits(ruler.traits, self.rng)
                ruler.children_count += 1
            else:
                col_house = generate_house_name(self.rng, self._existing_houses)
                self._existing_houses.add(col_house)
                self.world.house_founding_years[col_house] = self.world.year
                parent_id = None
                col_traits = random_traits(self.rng)

            col_age = self.rng.randint(20, 32)
            founder = Character(
                id=self.world.allocate_character_id(),
                name=generate_person_name(self.rng),
                house=col_house,
                age=col_age,
                parent_id=parent_id,
                alive=True,
                traits=col_traits,
                birth_year=self.world.year - col_age,
                settlement_id=new_sid,
                role="FOUNDER",
            )
            self.world.characters[founder.id] = founder
            self._living_char_ids.add(founder.id)
            self._active_houses.add(col_house)

            colony = Settlement(
                id=new_sid,
                name=target.name,
                population=settlers,
                food=max(120.0, food_share),
                x=target.x,
                y=target.y,
                tech_level=round(max(1.0, s.tech_level * 0.90), 3),
                ruler_id=founder.id,
                is_danger_zone=target.is_danger_zone,
                biome=target.biome,
                region_id=target.id,
                founded_year=self.world.year,
                fortification=0.12 if target.is_danger_zone else 0.05,
                allies={s.id},
            )
            s.allies.add(colony.id)
            self.world.settlements[colony.id] = colony
            target.settled_by = colony.id

            impact = 8 if target.biome == Biome.DRAGON_PEAKS else (7 if target.is_danger_zone else 6)
            self._emit(
                event_type="COLONY_FOUNDED",
                impact_score=impact,
                actor_ids=[ruler.id, founder.id],
                settlement_id=colony.id,
                summary=(
                    f"Expedition from {s.name} founded {colony.name} in the {colony.biome.value}, "
                    f"led by {founder.name} of House {founder.house} with {settlers} settlers."
                ),
            )
        else:
            # Relic & lore haul
            relic_boost = round(0.18 * target.relic_richness, 3)
            s.tech_level = round(min(10.0, s.tech_level + relic_boost), 3)
            s.relics += 1
            self._emit(
                event_type="RELIC_DISCOVERED",
                impact_score=6 if target.relic_richness >= 1.8 else 4,
                actor_ids=[ruler.id],
                settlement_id=s.id,
                summary=(
                    f"Explorers from {s.name} charted {target.name} ({target.biome.value}) "
                    f"and returned with ancient relics (+{relic_boost:.2f} tech)."
                ),
            )

    def _act_attempt_dragon_bond(self, s: Settlement, ruler: Character) -> None:
        if self.world.year < self._bond_cd.get(s.id, 0):
            self._act_research_arcane(s, ruler)
            return
        self._bond_cd[s.id] = self.world.year + 45
        self._dragonbond_attempts += 1

        skill = (
            0.35 * ruler.trait("courage")
            + 0.40 * ruler.trait("cunning")
            + 0.25 * ruler.trait("curiosity")
        )
        peak_bonus = 0.015 if s.biome == Biome.DRAGON_PEAKS else 0.0
        tech_bonus = min(0.015, max(0.0, (s.tech_level - 1.8) * 0.003))
        success_prob = clamp(0.004 + 0.024 * skill + peak_bonus + tech_bonus, 0.005, 0.048)

        if self.rng.random() < success_prob:
            self.world.dragonbond_houses.add(ruler.house)
            self.world.ever_bonded_houses.add(ruler.house)
            ruler.is_dragon_tamer = True
            self._dragonbond_forged_count += 1
            s.tech_level = round(min(10.0, s.tech_level + 0.40), 3)
            self._emit(
                event_type="DRAGONBOND_FORGED",
                impact_score=10,
                actor_ids=[ruler.id],
                settlement_id=s.id,
                summary=(
                    f"TURNING POINT: {ruler.name} of House {ruler.house} ventured into the wyrm lairs "
                    f"near {s.name} and forged a bloodline Dragonbond! House {ruler.house} now commands the flame."
                ),
            )
        else:
            # High risk of death on failed taming
            casualties = max(8, int(s.population * 0.07))
            s.population = max(15, s.population - casualties)
            if self.rng.random() < 0.62:
                self._kill_character(ruler, "incinerated attempting a Dragonbond")
                self._emit(
                    event_type="DRAGONBOND_FAILED",
                    impact_score=8,
                    actor_ids=[ruler.id],
                    settlement_id=s.id,
                    summary=(
                        f"{ruler.name} of House {ruler.house} died in dragonfire attempting to forge a "
                        f"Dragonbond outside {s.name}."
                    ),
                )
            else:
                self._emit(
                    event_type="DRAGONBOND_FAILED",
                    impact_score=5,
                    actor_ids=[ruler.id],
                    settlement_id=s.id,
                    summary=(
                        f"{ruler.name} of House {ruler.house} survived a failed Dragonbond ritual near {s.name}, "
                        f"losing {casualties} retainers."
                    ),
                )

    def _act_diplomacy(self, s: Settlement, ruler: Character) -> None:
        living_others = [o for o in self.world.living_settlements() if o.id != s.id]
        if not living_others:
            return
        unallied = [o for o in living_others if o.id not in s.allies]
        if unallied:
            partner = min(unallied, key=lambda o: math.hypot(o.x - s.x, o.y - s.y))
            p_ruler = self.world.characters.get(partner.ruler_id) if partner.ruler_id else None
            p_emp = p_ruler.trait("empathy") if (p_ruler and p_ruler.alive) else 0.5
            accept_prob = clamp(0.35 + 0.35 * ruler.trait("empathy") + 0.30 * p_emp, 0.15, 0.90)
            if self.rng.random() < accept_prob:
                s.allies.add(partner.id)
                partner.allies.add(s.id)
                s.rivals.discard(partner.id)
                partner.rivals.discard(s.id)
                # Tech diffusion between allies
                avg_t = (s.tech_level + partner.tech_level) / 2.0
                if s.tech_level < avg_t:
                    s.tech_level = round(s.tech_level + (avg_t - s.tech_level) * 0.25, 3)
                if partner.tech_level < avg_t:
                    partner.tech_level = round(partner.tech_level + (avg_t - partner.tech_level) * 0.25, 3)
                self._emit(
                    event_type="ALLIANCE_FORMED",
                    impact_score=5,
                    actor_ids=[aid for aid in (ruler.id, partner.ruler_id) if aid is not None],
                    settlement_id=s.id,
                    summary=(
                        f"{s.name} (House {ruler.house}) forged a trade alliance with {partner.name}, "
                        f"sharing food routes and arcane knowledge."
                    ),
                )
        else:
            # Aid a hungry ally if any
            needy = [self.world.settlements[aid] for aid in s.allies if self.world.settlements[aid].alive]
            if needy:
                target = min(needy, key=lambda o: o.food / max(o.population, 1))
                if s.food > s.population * 1.6 and target.food < target.population * 1.1:
                    gift = min(s.food * 0.15, target.population * 0.5)
                    s.food -= gift
                    target.food += gift

    def _act_raid_conquer(self, s: Settlement, ruler: Character) -> None:
        if self.world.year < self._war_cd.get(s.id, 0):
            return
        targets = [
            o for o in self.world.living_settlements()
            if o.id != s.id and o.id not in s.allies
        ]
        if not targets:
            return
        self._war_cd[s.id] = self.world.year + 14
        self._wars_fought += 1

        defender = min(targets, key=lambda o: math.hypot(o.x - s.x, o.y - s.y))
        def_ruler = self.world.characters.get(defender.ruler_id) if defender.ruler_id else None

        atk_dragon = 1.95 if self.world.settlement_is_dragon_shielded(s) else 1.0
        def_dragon = 1.95 if self.world.settlement_is_dragon_shielded(defender) else 1.0

        atk_power = (
            s.population
            * (1.0 + 0.15 * s.tech_level + 0.30 * ruler.trait("courage") + 0.25 * ruler.trait("cunning"))
            * atk_dragon
            * self.rng.uniform(0.80, 1.20)
        )
        def_power = (
            defender.population
            * (1.0 + 0.15 * defender.tech_level + 0.45 * defender.fortification)
            * def_dragon
            * self.rng.uniform(0.80, 1.20)
        )

        s.rivals.add(defender.id)
        defender.rivals.add(s.id)

        if atk_power > def_power * 1.35:
            # Decisive conquest: install a governor from the conquering house!
            atk_loss = max(8, int(s.population * 0.08))
            def_loss = max(15, int(defender.population * 0.24))
            s.population = max(25, s.population - atk_loss)
            defender.population = max(20, defender.population - def_loss)

            loot = defender.food * 0.30
            defender.food = max(0.0, defender.food - loot)
            s.food += loot

            if def_ruler and def_ruler.alive:
                self._kill_character(def_ruler, f"slain defending {defender.name} against {s.name}")

            # Install new governor from conquering house
            gov_age = self.rng.randint(22, 36)
            governor = Character(
                id=self.world.allocate_character_id(),
                name=generate_person_name(self.rng),
                house=ruler.house,
                age=gov_age,
                parent_id=ruler.id,
                alive=True,
                traits=inherit_traits(ruler.traits, self.rng),
                birth_year=self.world.year - gov_age,
                settlement_id=defender.id,
                role="RULER",
            )
            ruler.children_count += 1
            self.world.characters[governor.id] = governor
            self._living_char_ids.add(governor.id)
            defender.ruler_id = governor.id
            # New ruler brings settlement into alliance with conqueror
            s.allies.add(defender.id)
            defender.allies.add(s.id)

            dragon_tag = " with dragonfire" if atk_dragon > 1.0 else ""
            self._emit(
                event_type="SETTLEMENT_CONQUERED",
                impact_score=9 if atk_dragon > 1.0 or def_dragon > 1.0 else 8,
                actor_ids=[aid for aid in (ruler.id, def_ruler.id if def_ruler else None, governor.id) if aid],
                settlement_id=defender.id,
                summary=(
                    f"{ruler.name} of House {ruler.house} marched from {s.name} and conquered {defender.name}"
                    f"{dragon_tag}, installing {governor.name} of House {ruler.house} as ruler."
                ),
            )
        elif atk_power > def_power:
            # Successful raid
            atk_loss = max(6, int(s.population * 0.07))
            def_loss = max(10, int(defender.population * 0.14))
            s.population = max(20, s.population - atk_loss)
            defender.population = max(20, defender.population - def_loss)
            loot = defender.food * 0.22
            defender.food = max(0.0, defender.food - loot)
            s.food += loot
            self._emit(
                event_type="WAR_RAID",
                impact_score=6,
                actor_ids=[aid for aid in (ruler.id, def_ruler.id if def_ruler else None) if aid],
                settlement_id=defender.id,
                summary=(
                    f"Raiders from {s.name} plundered {defender.name} ({def_loss} defenders lost, "
                    f"{int(loot)} food seized)."
                ),
            )
        else:
            # Repelled attack; conquering ruler risks death in battle
            atk_loss = max(12, int(s.population * 0.14))
            def_loss = max(6, int(defender.population * 0.07))
            s.population = max(20, s.population - atk_loss)
            defender.population = max(20, defender.population - def_loss)
            ruler_killed = self.rng.random() < 0.30
            if ruler_killed:
                self._kill_character(ruler, f"slain leading a failed assault on {defender.name}")
            self._emit(
                event_type="WAR_REPELLED",
                impact_score=7 if ruler_killed else 5,
                actor_ids=[aid for aid in (ruler.id, def_ruler.id if def_ruler else None) if aid],
                settlement_id=defender.id,
                summary=(
                    f"{defender.name} repelled an assault from {s.name} ({atk_loss} attackers lost)"
                    + (f", slaying {ruler.name} of House {ruler.house} in battle." if ruler_killed else ".")
                ),
            )

    # ------------------------------------------------------------------
    # PHASE 4: Aging, Death, Succession & Dynasty Lifecycle
    # ------------------------------------------------------------------
    def _phase_aging_and_succession(self) -> None:
        living_chars = [self.world.characters[cid] for cid in sorted(self._living_char_ids)]

        # 1. Age characters & evaluate mortality
        for c in living_chars:
            c.age += 1
            s = self.world.settlements.get(c.settlement_id) if c.settlement_id else None
            tech_bonus = min(14.0, s.tech_level * 1.4) if (s and s.alive) else 0.0

            # Annual mortality hazard
            if c.age < 42:
                death_prob = 0.004
            elif c.age < 60:
                death_prob = 0.012 + (c.age - 42) * 0.0018
            else:
                effective_age = max(55.0, c.age - tech_bonus)
                death_prob = 0.045 + ((effective_age - 55.0) ** 1.55) * 0.0045

            if self.rng.random() < clamp(death_prob, 0.0, 0.85):
                cause = "old age" if c.age >= 58 else "illness"
                self._kill_character(c, cause)

        # 2. Heirs born to living rulers (kept lean: max 2 living heirs per settlement/ruler)
        living_by_house: dict[str, list[Character]] = {}
        for cid in self._living_char_ids:
            c = self.world.characters[cid]
            living_by_house.setdefault(c.house, []).append(c)

        for s in self.world.living_settlements():
            ruler = self.world.characters.get(s.ruler_id) if s.ruler_id else None
            if not ruler or not ruler.alive:
                continue
            house_members = living_by_house.get(ruler.house, [])
            unlanded_heirs = [
                m for m in house_members
                if m.id != ruler.id and m.role == "HEIR" and m.settlement_id == s.id
            ]
            # Dragonbound dynasties guard their bloodline carefully (slightly higher heir cap)
            is_bonded = ruler.house in self.world.dragonbond_houses
            heir_cap = 3 if is_bonded else 2
            birth_base = 0.125 if is_bonded else 0.095
            if 20 <= ruler.age <= 48 and len(unlanded_heirs) < heir_cap and ruler.children_count < 5:
                famine_penalty = 0.45 if (s.food / max(s.population, 1)) < 0.7 else 1.0
                if self.rng.random() < (birth_base * famine_penalty):
                    child = Character(
                        id=self.world.allocate_character_id(),
                        name=generate_person_name(self.rng),
                        house=ruler.house,
                        age=0,
                        parent_id=ruler.id,
                        alive=True,
                        traits=inherit_traits(ruler.traits, self.rng),
                        birth_year=self.world.year,
                        settlement_id=s.id,
                        role="HEIR",
                    )
                    ruler.children_count += 1
                    self.world.characters[child.id] = child
                    self._living_char_ids.add(child.id)
                    living_by_house.setdefault(child.house, []).append(child)

        # 3. Resolve succession for any living settlement whose ruler died
        for s in self.world.living_settlements():
            ruler = self.world.characters.get(s.ruler_id) if s.ruler_id else None
            if ruler and ruler.alive:
                continue
            self._resolve_succession(s, ruler)

        # 4. Check for any Dragonbond houses whose last living member has perished
        self._audit_extinct_houses()

    def _resolve_succession(self, s: Settlement, old_ruler: Character | None) -> None:
        old_house = old_ruler.house if old_ruler else None
        active_ruler_ids = {
            st.ruler_id for st in self.world.living_settlements() if st.ruler_id is not None
        }

        heir: Character | None = None
        if old_house:
            # Prefer direct child of old_ruler, then any unlanded living member of old_house
            candidates = [
                self.world.characters[cid] for cid in self._living_char_ids
                if self.world.characters[cid].house == old_house and cid not in active_ruler_ids
            ]
            if candidates:
                direct = [c for c in candidates if old_ruler and c.parent_id == old_ruler.id]
                pool = direct if direct else candidates
                heir = max(pool, key=lambda c: c.age)

        if heir is not None:
            heir.role = "RULER"
            heir.settlement_id = s.id
            s.ruler_id = heir.id
            is_bonded = heir.house in self.world.dragonbond_houses
            self._emit(
                event_type="SUCCESSION",
                impact_score=6 if is_bonded else 3,
                actor_ids=[aid for aid in (old_ruler.id if old_ruler else None, heir.id) if aid],
                settlement_id=s.id,
                summary=(
                    f"{heir.name} (age {heir.age}) inherited rule of {s.name}, continuing House {heir.house}"
                    + (" and its Dragonbond." if is_bonded else ".")
                ),
            )
            return

        # No heir of old house available -> new noble house rises from the settlement
        new_house = generate_house_name(self.rng, self._existing_houses)
        self._existing_houses.add(new_house)
        self._active_houses.add(new_house)
        self.world.house_founding_years[new_house] = self.world.year

        age = self.rng.randint(22, 36)
        new_ruler = Character(
            id=self.world.allocate_character_id(),
            name=generate_person_name(self.rng),
            house=new_house,
            age=age,
            parent_id=None,
            alive=True,
            traits=random_traits(self.rng),
            birth_year=self.world.year - age,
            settlement_id=s.id,
            role="RULER",
        )
        self.world.characters[new_ruler.id] = new_ruler
        self._living_char_ids.add(new_ruler.id)
        s.ruler_id = new_ruler.id

        self._emit(
            event_type="NEW_DYNASTY_RISEN",
            impact_score=6 if (old_house in self.world.dragonbond_houses) else 5,
            actor_ids=[new_ruler.id],
            settlement_id=s.id,
            summary=(
                f"With no surviving heir of House {old_house or 'Unknown'} in {s.name}, "
                f"{new_ruler.name} founded House {new_house} and claimed leadership."
            ),
        )

    def _audit_extinct_houses(self) -> None:
        living_houses = {self.world.characters[cid].house for cid in self._living_char_ids}
        extinct_now = [h for h in self._active_houses if h not in living_houses]
        for house in sorted(extinct_now):
            self._active_houses.discard(house)
            founded = self.world.house_founding_years[house]
            self.world.house_extinction_years[house] = self.world.year
            lifespan = self.world.year - founded
            if house in self.world.dragonbond_houses:
                self.world.dragonbond_houses.discard(house)
                self._dragonbond_lost_count += 1
                self._emit(
                    event_type="DRAGONBOND_LOST",
                    impact_score=10,
                    summary=(
                        f"END OF AN ERA: House {house} went extinct after {lifespan} years. "
                        f"Their bloodline Dragonbond died with them, leaving the eastern corridor vulnerable once more."
                    ),
                )
            elif lifespan >= 120:
                self._emit(
                    event_type="DYNASTY_EXTINCT",
                    impact_score=6,
                    summary=f"Noble House {house} went extinct after enduring for {lifespan} years.",
                )

    def _kill_character(self, c: Character, cause: str) -> None:
        if not c.alive:
            return
        c.alive = False
        c.death_year = self.world.year
        c.death_cause = cause
        self._living_char_ids.discard(c.id)

    def _destroy_settlement(self, s: Settlement, cause: str, impact_score: int) -> None:
        if not s.alive:
            return
        s.alive = False
        s.destroyed_year = self.world.year
        s.population = 0
        self._settlements_razed += 1

        region = self.world.regions[s.region_id]
        if region.settled_by == s.id:
            region.settled_by = None

        # Any tracked characters residing in the destroyed settlement perish
        dead_actors: list[int] = []
        for cid in sorted(self._living_char_ids):
            c = self.world.characters[cid]
            if c.settlement_id == s.id:
                self._kill_character(c, f"perished in the fall of {s.name} ({cause})")
                dead_actors.append(c.id)

        self._emit(
            event_type="SETTLEMENT_RAZED",
            impact_score=impact_score,
            actor_ids=dead_actors,
            settlement_id=s.id,
            summary=f"{s.name} ({s.biome.value}) fell to {cause} and was reduced to ruins.",
        )

    def _check_continent_extinction(self) -> bool:
        if self.world.extinct:
            return True
        if not self.world.living_settlements():
            self.world.extinct = True
            self.world.extinction_year = self.world.year
            self._audit_extinct_houses()
            self._emit(
                event_type="CONTINENT_EXTINCTION",
                impact_score=10,
                summary=(
                    f"EXTINCTION: The last surviving settlement perished in year {self.world.year}. "
                    f"Humanity vanished from the dragon continent."
                ),
            )
            return True
        return False
