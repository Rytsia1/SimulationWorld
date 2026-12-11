"""Trait-based Utility Scoring AI for settlement rulers."""

from __future__ import annotations

import random

from simworld.ambitions import AMBITION_CATALOG, FLAW_CATALOG, PERSONALITY_TRAIT_CATALOG
from simworld.models import Biome, Character, Settlement, World
from simworld.races import get_race_spec

ACTIONS: tuple[str, ...] = (
    "FARM_STOCKPILE",
    "RESEARCH_ARCANE",
    "FORTIFY_SHELTER",
    "EVACUATE_RELOCATE",
    "LAUNCH_EXPEDITION",
    "ATTEMPT_DRAGON_BOND",
    "DIPLOMACY_TRADE",
    "RAID_CONQUER",
)


def choose_ruler_action(
    world: World,
    settlement: Settlement,
    ruler: Character,
    rng: random.Random,
    max_active_settlements: int = 16,
    living_settlements: list[Settlement] | None = None,
) -> tuple[str, dict[str, float]]:
    """Compute Utility Scores for all feasible actions and return the winning action."""
    tr = ruler.traits
    courage = tr.get("courage", 0.5)
    cunning = tr.get("cunning", 0.5)
    ambition = tr.get("ambition", 0.5)
    caution = tr.get("caution", 0.5)
    empathy = tr.get("empathy", 0.5)
    curiosity = tr.get("curiosity", 0.5)

    food_ratio = settlement.food / max(settlement.population, 1)
    years_to_migration = 60 - (world.year % 60)
    if years_to_migration == 60:
        years_to_migration = 0
    shielded = world.settlement_is_dragon_shielded(settlement)
    region = world.regions[settlement.region_id]

    all_living = living_settlements if living_settlements is not None else [s for s in world.settlements.values() if s.alive]
    sid = settlement.id
    active_count = len(all_living)
    has_others = active_count > 1
    has_world_map = world.world_map is not None
    if has_world_map:
        has_unsettled = True
        has_safe_unsettled = True
    else:
        unsettled_regions = [r for r in world.regions.values() if r.settled_by is None]
        has_unsettled = bool(unsettled_regions)
        has_safe_unsettled = any(not r.is_danger_zone for r in unsettled_regions)

    scores: dict[str, float] = {}

    # 1. FARM_STOCKPILE: urgent when food buffer is thin; favored by cautious/empathetic rulers
    food_urgency = max(0.0, 2.2 - food_ratio) * 0.95
    scores["FARM_STOCKPILE"] = (
        0.35
        + food_urgency
        + 0.30 * caution
        + 0.25 * empathy
        - 0.10 * ambition
    )

    # 2. RESEARCH_ARCANE: boosted by curiosity, cunning, and region's relic richness
    tech_headroom = max(0.15, 1.0 - (settlement.tech_level / 12.0))
    scores["RESEARCH_ARCANE"] = (
        0.30
        + (0.55 * curiosity + 0.35 * cunning) * tech_headroom
        + 0.22 * region.relic_richness
    )

    # 3. FORTIFY_SHELTER: critical in danger zones before migration (Dragon Calendar improves foresight)
    warning_window = 34 if "dragon_calendar" in settlement.known_techs else 22
    if settlement.is_danger_zone and not shielded and settlement.fortification < 0.95:
        imminence = max(0.0, (warning_window - years_to_migration) / float(warning_window))
        fort_gap = 1.0 - settlement.fortification
        scores["FORTIFY_SHELTER"] = (
            0.25
            + 1.15 * imminence * fort_gap
            + 0.55 * caution
            + 0.15 * cunning
        )
    elif settlement.fortification < 0.50 and has_others:
        scores["FORTIFY_SHELTER"] = 0.20 + 0.38 * caution * (0.6 - settlement.fortification)
    else:
        scores["FORTIFY_SHELTER"] = -1.0

    # 4. EVACUATE_RELOCATE: Lightfoot Halflings excel at quick relocation out of danger zones
    spec = get_race_spec(settlement.subrace_id)
    reloc_bonus = 0.45 if spec.has_trait("fast_relocation") else 0.0
    if (
        settlement.is_danger_zone
        and not shielded
        and years_to_migration <= (10 if spec.has_trait("fast_relocation") else 6)
        and settlement.fortification < (0.55 if spec.has_trait("fast_relocation") else 0.38)
        and has_safe_unsettled
        and settlement.population < 550
    ):
        scores["EVACUATE_RELOCATE"] = (
            0.35
            + reloc_bonus
            + 1.10 * caution
            - 0.70 * courage
            - 0.30 * ambition
        )
    else:
        scores["EVACUATE_RELOCATE"] = -1.0

    # 5. LAUNCH_EXPEDITION: smart race-aware grid expansion (COASTAL maritime boost; UNDERGROUND harder outward expansion)
    if has_unsettled and settlement.population >= 130 and food_ratio >= 1.15:
        crowd_ratio = settlement.population / max(region.carrying_capacity * (1.0 + 0.25 * settlement.tech_level), 100.0)
        slot_factor = 1.0 if active_count < max_active_settlements else 0.35
        exp_race_mod = -0.32 if spec.has_trait("low_expansion") else (0.25 if spec.has_trait("rapid_reconstruction") else 0.0)
        biome_exp_mod = 0.16 if settlement.biome == Biome.COASTAL else (-0.24 if settlement.biome == Biome.UNDERGROUND else 0.0)
        scores["LAUNCH_EXPEDITION"] = (
            (0.28 + 0.55 * curiosity + 0.42 * courage + 0.35 * ambition + 0.55 * min(crowd_ratio, 1.3) + exp_race_mod + biome_exp_mod)
            * slot_factor
            - 0.28 * caution
        )
    else:
        scores["LAUNCH_EXPEDITION"] = -1.0

    # 6. ATTEMPT_DRAGON_BOND: very rare, high-risk turning point in danger zones / VOLCANIC ridges
    if (
        settlement.is_danger_zone
        and not shielded
        and settlement.tech_level >= 1.8
        and settlement.population >= 90
        and len(world.dragonbond_houses) < 2
        and courage >= 0.62
        and cunning >= 0.50
    ):
        peak_bonus = 0.55 if settlement.biome == Biome.VOLCANIC else 0.10
        scores["ATTEMPT_DRAGON_BOND"] = (
            0.15
            + peak_bonus
            + 0.80 * courage
            + 0.50 * ambition
            + 0.45 * cunning
            - 0.85 * caution
        )
    else:
        scores["ATTEMPT_DRAGON_BOND"] = -1.0

    # 7. DIPLOMACY_TRADE: trade pacts & alliances with neighboring settlements
    allies_set = settlement.allies
    if has_others:
        has_unallied = False
        for o in all_living:
            if o.id != sid and o.id not in allies_set:
                has_unallied = True
                break
        ally_opportunity = 0.25 if has_unallied else 0.05
        scores["DIPLOMACY_TRADE"] = (
            0.22
            + ally_opportunity
            + 0.60 * empathy
            + 0.25 * cunning
            - 0.20 * ambition
        )
    else:
        scores["DIPLOMACY_TRADE"] = -1.0

    # 8. RAID_CONQUER: border raids against foreign rivals (feeds diplomatic grievances & wars)
    has_raid_target = False
    if has_others and settlement.population >= 160 and food_ratio >= 1.0:
        sfid = settlement.faction_id
        for o in all_living:
            if o.id != sid and o.faction_id != sfid and o.id not in allies_set:
                has_raid_target = True
                break
    if has_raid_target:
        dragon_power_bonus = 0.55 if shielded else 0.0
        scores["RAID_CONQUER"] = (
            0.05
            + dragon_power_bonus
            + 0.75 * ambition
            + 0.35 * courage
            + 0.20 * cunning
            - 0.70 * empathy
            - 0.35 * caution
        )
    else:
        scores["RAID_CONQUER"] = -1.0

    # Apply Personality Traits, Psychological Complexes/Flaws & Active Ambition biases in-place (zero dict alloc)
    for tid in ruler.personality_traits:
        spec_pt = PERSONALITY_TRAIT_CATALOG.get(tid)
        if spec_pt is not None:
            for act, bias in spec_pt.ai_biases:
                sc = scores.get(act, -1.0)
                if sc > -0.5:
                    scores[act] = sc + bias
    for fid in ruler.flaws:
        spec_fl = FLAW_CATALOG.get(fid)
        if spec_fl is not None:
            for act, bias in spec_fl.ai_biases:
                sc = scores.get(act, -1.0)
                if sc > -0.5:
                    scores[act] = sc + bias
    if ruler.ambition_id and ruler.ambition_status == "ACTIVE":
        spec_amb = AMBITION_CATALOG.get(ruler.ambition_id)
        if spec_amb is not None:
            for act, bias in spec_amb.ai_biases:
                sc = scores.get(act, -1.0)
                if sc > -0.5:
                    scores[act] = sc + bias

    # Deterministic slight jitter so rulers don't stay locked into a single action forever
    best_action = "FARM_STOCKPILE"
    best_val = -1e9
    uniform = rng.uniform
    for act, score in scores.items():
        val = (score + uniform(-0.18, 0.18)) if score > -0.5 else score
        if val > best_val:
            best_val = val
            best_action = act
    return best_action, scores
