"""Named technology catalog, Archive management, Knowledge Diffusion, and Tech Loss/Rediscovery."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Callable

from simworld.artifacts import get_settlement_artifact_research_bonus
from simworld.abilities import class_bonus, skill_bonus
from simworld.ecology import get_firelichen_research_bonus
from simworld.models import Biome, Character, DiplomacyStatus, Region, Settlement, World
from simworld.races import get_race_spec
from simworld.world_map import BIOME_PROFILES


@dataclass(frozen=True, slots=True)
class TechSpec:
    id: str
    label: str
    tier: int
    weight: float
    prereqs: tuple[str, ...] = ()
    description: str = ""


TECH_CATALOG: dict[str, TechSpec] = {
    "crop_rotation": TechSpec("crop_rotation", "Crop Rotation", 1, 0.65, (), "+12% agricultural yield"),
    "ironworking": TechSpec("ironworking", "Ironworking", 1, 0.70, (), "+18% military combat power"),
    "stone_vaults": TechSpec("stone_vaults", "Stone Fire-Vaults", 1, 0.75, (), "+1.8 defense and dragonfire resilience"),
    "dragon_calendar": TechSpec("dragon_calendar", "Dragon Calendar", 1, 0.70, (), "Early migration prediction & shelter readiness"),
    "shipwrighting": TechSpec("shipwrighting", "Shipwrighting", 2, 0.75, ("ironworking",), "Safer expeditions & stronger trade bonuses"),
    "archival_ink": TechSpec("archival_ink", "Archival Ink & Vellum", 2, 0.75, ("crop_rotation",), "Enables Great Libraries & reduces archive burn risk"),
    "siege_engineering": TechSpec("siege_engineering", "Siege Engineering", 2, 0.85, ("ironworking", "stone_vaults"), "+25% siege assault strength"),
    "printing_press": TechSpec("printing_press", "Printing Press", 2, 0.90, ("archival_ink",), "Rapid knowledge diffusion & resilient copies"),
    "gunpowder": TechSpec("gunpowder", "Black Gunpowder", 3, 0.95, ("ironworking", "siege_engineering"), "+30% battle & siege firepower"),
    "alchemical_fire": TechSpec("alchemical_fire", "Alchemical Fire", 3, 0.85, ("archival_ink",), "+20% city defense & battle lethality"),
    "wyrm_lore": TechSpec("wyrm_lore", "Ancient Wyrm Lore", 3, 0.95, ("dragon_calendar", "archival_ink"), "+45% Dragonbond ritual success chance"),
    "runic_metallurgy": TechSpec("runic_metallurgy", "Runic Metallurgy", 4, 1.00, ("ironworking", "wyrm_lore"), "+25% military strength & +2.2 defense"),
    "mythallar_core": TechSpec("mythallar_core", "Mythallar Arcane Core", 4, 1.10, ("alchemical_fire", "wyrm_lore"), "High-magic floating city core: booms while The Weave holds, collapses in Spellplague"),
    "netherese_arcana": TechSpec("netherese_arcana", "Netherese High Arcana", 5, 1.20, ("mythallar_core", "runic_metallurgy"), "Apex forbidden magic enabling Ascension Rituals (Karsus's Folly risk)"),
}

ARCANE_TECH_IDS: frozenset[str] = frozenset({
    "alchemical_fire",
    "wyrm_lore",
    "runic_metallurgy",
    "mythallar_core",
    "netherese_arcana",
})

APEX_ARCANE_TECH_IDS: frozenset[str] = frozenset({
    "mythallar_core",
    "netherese_arcana",
})

TECH_IDS_ORDERED: tuple[str, ...] = tuple(TECH_CATALOG.keys())
_TECH_WEIGHTS: dict[str, float] = {k: v.weight for k, v in TECH_CATALOG.items()}
_BIOME_BASE_DEF: dict[Biome, float] = {b: p.base_defense for b, p in BIOME_PROFILES.items()}
_PLAINS_BASE_DEF: float = BIOME_PROFILES[Biome.PLAINS].base_defense

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]


def compute_tech_level(known_techs: set[str], relics: int = 0) -> float:
    """Derive numeric tech_level directly from known named technologies + small relic mastery."""
    weight_sum = 0.0
    for t in known_techs:
        w = _TECH_WEIGHTS.get(t)
        if w is not None:
            weight_sum += w
    relic_bonus = relics * 0.06
    if relic_bonus > 1.0:
        relic_bonus = 1.0
    val = 1.0 + weight_sum + relic_bonus
    return round(10.0 if val > 10.0 else val, 3)


def recompute_settlement_defense_only(s: Settlement) -> None:
    """Fast-path defense_level sync when only fortification/bonuses changed (no tech change)."""
    spec = get_race_spec(s.subrace_id)
    kt = s.known_techs
    tech_def = 0.0
    if kt:
        if "stone_vaults" in kt:
            tech_def += 1.8
        if "alchemical_fire" in kt:
            tech_def += 1.0
        if "runic_metallurgy" in kt:
            tech_def += 2.2
    race_def = 0.0
    if spec.has_trait("fortress_mastery"):
        race_def += 2.2
    if s.biome == Biome.FOREST and spec.has_trait("forest_defense"):
        race_def += 2.5
    raw_def = (
        _BIOME_BASE_DEF.get(s.biome, _PLAINS_BASE_DEF)
        + s.fortification * 4.5
        + tech_def
        + race_def
        + s.eco_defense_bonus
        + s.weave_defense_delta
        + s.artifact_defense_bonus
        + s.trade_defense_bonus
        + s.faith_defense_bonus
        + s.mythal_defense_bonus
        + s.urban_defense_bonus
        + s.wonder_defense_bonus
        + s.ancient_defense_bonus
        + s.specialization_defense_bonus
    )
    if raw_def < 0.5:
        s.defense_level = 0.5
    elif raw_def > 10.0:
        s.defense_level = 10.0
    else:
        s.defense_level = round(raw_def, 2)


def recompute_settlement_derived_stats(s: Settlement) -> None:
    """Sync settlement tech_level and defense_level from known_techs + fortification + race traits."""
    spec = get_race_spec(s.subrace_id)
    base_tech = compute_tech_level(s.known_techs, s.relics)
    if s.has_archive and spec.has_trait("archive_mastery"):
        base_tech = round(min(10.0, base_tech + 0.35), 3)
    s.tech_level = base_tech
    recompute_settlement_defense_only(s)


def research_settlement_knowledge(
    world: World,
    s: Settlement,
    ruler: Character,
    rng: random.Random,
    emit: EmitFn,
) -> None:
    """Advance archive construction, invent new tech, or independently rediscover a lost tech."""
    region = world.regions[s.region_id]

    # 1. Build or upgrade Archive if settlement has grown
    if not s.has_archive and s.population >= 130 and rng.random() < (0.14 + 0.16 * ruler.trait("curiosity")):
        s.has_archive = True
        s.archive_level = 1
        emit(
            "ARCHIVE_BUILT",
            5,
            f"{ruler.name} of House {ruler.house} established a Scribal Archive in {s.name} to preserve lore.",
            [ruler.id],
            s.id,
        )
        return

    if s.has_archive and s.archive_level < 3:
        can_tier2 = s.archive_level == 1 and s.population >= 320 and (
            "archival_ink" in s.known_techs or len(s.known_techs) >= 3
        )
        can_tier3 = s.archive_level == 2 and s.population >= 750 and (
            "printing_press" in s.known_techs or len(s.known_techs) >= 6
        )
        if (can_tier2 or can_tier3) and rng.random() < (0.06 + 0.08 * ruler.trait("curiosity")):
            s.archive_level += 1
            tier_name = "Great Library" if s.archive_level == 2 else "Grand Citadel Archive"
            emit(
                "ARCHIVE_BUILT",
                6,
                f"{ruler.name} of House {ruler.house} expanded the archives of {s.name} into a {tier_name}.",
                [ruler.id],
                s.id,
            )

    # 2. Candidate technologies whose prerequisites are satisfied
    if len(s.known_techs) >= len(TECH_CATALOG):
        return
    # Block arcane tech research during a global Spellplague or inside a Dead Magic Zone
    from simworld.weave import is_in_dead_magic_zone

    magic_blocked = (world.spellplague_until > 0 and world.year <= world.spellplague_until) or is_in_dead_magic_zone(
        world, s.x, s.y
    )
    candidates = [
        tid
        for tid in TECH_IDS_ORDERED
        if tid not in s.known_techs
        and not (magic_blocked and tid in ARCANE_TECH_IDS)
        and all(pr in s.known_techs for pr in TECH_CATALOG[tid].prereqs)
    ]
    if not candidates:
        return

    archive_mult = 1.0 + 0.45 * s.archive_level
    scholar_skill = 0.55 * ruler.trait("curiosity") + 0.45 * ruler.trait("cunning")
    # Independent reinvention of a civilization-wide lost tech requires Archive >= 2
    eligible = [
        tid
        for tid in candidates
        if (tid not in world.lost_techs) or (s.archive_level >= 2 and scholar_skill >= 0.58)
    ]
    if not eligible:
        return

    # Slight preference for lower-tier or lost techs when qualified; apply racial research bonuses
    race_spec = get_race_spec(s.subrace_id)
    if race_spec.has_trait("fast_ironworking") and "ironworking" in eligible and rng.random() < 0.55:
        chosen_id = "ironworking"
    else:
        chosen_id = rng.choice(eligible)
    spec = TECH_CATALOG[chosen_id]
    race_research_mult = 1.0
    if race_spec.has_trait("fast_research"):
        race_research_mult += 0.25
    if race_spec.has_trait("archive_mastery"):
        race_research_mult += 0.25
    if race_spec.has_trait("fast_ironworking") and chosen_id == "ironworking":
        race_research_mult += 0.85
    # VOLCANIC & UNDERGROUND high mineral_richness + Firelichen accelerate metallurgy & alchemy techs
    if region.relic_richness >= 1.8 and chosen_id in ("ironworking", "gunpowder", "siege_engineering", "runic_metallurgy"):
        race_research_mult += 0.45
    race_research_mult += get_firelichen_research_bonus(world, s, chosen_id)
    race_research_mult += class_bonus(ruler, "research") + 0.015 * skill_bonus(ruler, "Arcana")
    race_research_mult += get_settlement_artifact_research_bonus(world, s.id)
    if world.trade_routes:
        from simworld.trade import get_settlement_trade_research_bonus

        race_research_mult += get_settlement_trade_research_bonus(world, s.id)
    if world.pantheon:
        from simworld.pantheon import get_settlement_domain_modifier

        race_research_mult += get_settlement_domain_modifier(world, s, "tech_speed_bonus")
        if chosen_id in ("ironworking", "gunpowder", "siege_engineering", "runic_metallurgy"):
            race_research_mult += get_settlement_domain_modifier(world, s, "metallurgy_speed")
    if "academy" in s.buildings:
        race_research_mult += 0.18
    from simworld.civilizations import get_settlement_specialization_research_bonus

    race_research_mult += get_settlement_specialization_research_bonus(s)
    if s.cultural_diversity > 0.0 or s.refugee_strain_years > 0:
        from simworld.migrations import get_settlement_cultural_research_bonus

        race_research_mult += get_settlement_cultural_research_bonus(s)
    if s.ancient_secrets:
        from simworld.ancients import get_settlement_ancient_research_bonus

        race_research_mult += get_settlement_ancient_research_bonus(s)
    if s.culture_id and world.cultures:
        from simworld.cultures import get_settlement_culture_modifiers

        race_research_mult += get_settlement_culture_modifiers(world, s)["research_bonus"]
    if world.great_wonders:
        from simworld.wonders import get_settlement_wonder_research_bonus

        race_research_mult += get_settlement_wonder_research_bonus(world, s.id)

    base_prob = (
        (0.022 / max(1.0, spec.tier * 0.72))
        * (0.65 + scholar_skill)
        * archive_mult
        * (0.65 + 0.25 * region.relic_richness)
        * race_research_mult
    )

    if rng.random() < min(0.28, base_prob):
        s.known_techs.add(chosen_id)
        recompute_settlement_derived_stats(s)

        if chosen_id in world.lost_techs:
            world.lost_techs.discard(chosen_id)
            emit(
                "TECH_REDISCOVERED",
                10,
                f"KNOWLEDGE REBORN: Scholars in {s.name}'s archive under {ruler.name} (House {ruler.house}) "
                f"rediscovered the lost art of {spec.label}!",
                [ruler.id],
                s.id,
            )
        else:
            is_world_first = chosen_id not in world.discovered_techs_ever
            world.discovered_techs_ever.add(chosen_id)
            impact = 7 if (is_world_first and spec.tier >= 2) else (6 if is_world_first else 4)
            prefix = "World-first discovery: " if is_world_first else ""
            emit(
                "ARCANE_BREAKTHROUGH",
                impact,
                f"{prefix}{s.name} under {ruler.name} (House {ruler.house}) mastered {spec.label} ({spec.description}).",
                [ruler.id],
                s.id,
            )


def excavate_lost_tech_from_region(
    world: World,
    s: Settlement,
    ruler: Character,
    region: Region,
    rng: random.Random,
    emit: EmitFn,
) -> bool:
    """Attempt to recover buried or civilization-lost tech during an expedition to ruins."""
    pool = sorted(t for t in region.buried_techs if t not in s.known_techs)
    if not pool and region.biome in (Biome.VOLCANIC, Biome.UNDERGROUND) and world.lost_techs:
        pool = sorted(t for t in world.lost_techs if t not in s.known_techs)
    if not pool:
        return False

    chance = 0.42 + 0.25 * ruler.trait("curiosity") + 0.15 * ruler.trait("cunning")
    if rng.random() > min(0.88, chance):
        return False

    found_id = rng.choice(pool)
    spec = TECH_CATALOG[found_id]
    s.known_techs.add(found_id)
    region.buried_techs.discard(found_id)
    recompute_settlement_derived_stats(s)

    if found_id in world.lost_techs:
        world.lost_techs.discard(found_id)
        emit(
            "TECH_REDISCOVERED",
            10,
            f"EXCAVATION TRIUMPH: Explorers from {s.name} (House {ruler.house}) unearthed intact tablets of "
            f"{spec.label} in the ruins of {region.name}, restoring lost knowledge to civilization!",
            [ruler.id],
            s.id,
        )
    else:
        emit(
            "RELIC_DISCOVERED",
            7,
            f"Expedition from {s.name} recovered scrolls of {spec.label} from the ruins of {region.name}.",
            [ruler.id],
            s.id,
        )
    return True


def diffuse_knowledge_yearly(world: World, rng: random.Random) -> None:
    """Spread known technologies slowly among same-faction and allied settlements (boosted by Printing Press)."""
    living = world.living_settlements()
    if len(living) < 2:
        return

    allied_pairs: set[tuple[int, int]] | None = None
    rand = rng.random
    for s in living:
        if not s.known_techs:
            continue
        has_press = "printing_press" in s.known_techs
        spread_prob = 0.032 if has_press else (0.011 if s.has_archive else 0.004)
        if rand() > spread_prob:
            continue

        if allied_pairs is None:
            allied_pairs = set()
            for (fa, fb), rel in world.diplomacy.items():
                if rel.status == DiplomacyStatus.ALLIED:
                    allied_pairs.add((fa, fb))
                    allied_pairs.add((fb, fa))

        # Pick a recipient in the same faction or an allied faction
        partners = [
            other
            for other in living
            if other.id != s.id
            and (other.faction_id == s.faction_id or (s.faction_id, other.faction_id) in allied_pairs)
        ]
        if not partners:
            continue
        target = rng.choice(partners)
        diff = sorted(
            t for t in s.known_techs
            if t not in target.known_techs and all(pr in target.known_techs for pr in TECH_CATALOG[t].prereqs)
        )
        if not diff:
            continue
        tech_id = rng.choice(diff)
        target.known_techs.add(tech_id)
        recompute_settlement_derived_stats(target)


def burn_archive_and_check_loss(
    world: World,
    s: Settlement,
    cause: str,
    rng: random.Random,
    emit: EmitFn,
    severity: float = 0.65,
    actor_ids: list[int] | None = None,
) -> list[str]:
    """
    Burn a settlement's archive on city sack or dragon catastrophe, stripping known_techs.
    If no other living settlement in the world holds a lost technology, declare TECH_LOST (impact 10).
    """
    if not s.has_archive and not s.known_techs:
        return []

    # Printing press, archival ink, KNOWLEDGE domain & Dwarven archive_protection resist archive burning
    race_spec = get_race_spec(s.subrace_id)
    know_prot = 0.0
    if world.pantheon:
        from simworld.pantheon import get_settlement_domain_modifier

        know_prot = get_settlement_domain_modifier(world, s, "archive_protection")
    resilience = (
        (0.14 if "printing_press" in s.known_techs else 0.0)
        + (0.08 if "archival_ink" in s.known_techs else 0.0)
        + (0.42 if race_spec.has_trait("archive_protection") else 0.0)
        + know_prot
    )
    burn_chance = max(0.08, min(0.92, severity - resilience))
    if world.great_wonders:
        from simworld.wonders import get_settlement_wonder_archive_protection

        wonder_prot = get_settlement_wonder_archive_protection(world, s.id)
        if wonder_prot > 0.0:
            burn_chance *= 1.0 - wonder_prot
    if rng.random() > burn_chance:
        return []

    had_archive = s.has_archive
    prev_level = s.archive_level
    s.has_archive = False
    s.archive_level = 0

    lost_here: list[str] = []
    if s.known_techs:
        sorted_techs = sorted(s.known_techs)
        # Prefer losing higher-tier specialized technologies first (more realistic dark-age regression)
        sorted_techs.sort(key=lambda t: (TECH_CATALOG[t].tier, t), reverse=True)
        drop_count = min(len(sorted_techs), rng.randint(1, 3 if severity >= 0.75 else 2))
        lost_here = sorted_techs[:drop_count]
        region = world.regions[s.region_id]
        for tid in lost_here:
            s.known_techs.discard(tid)
            region.buried_techs.add(tid)
        recompute_settlement_derived_stats(s)

    if had_archive or len(lost_here) >= 2:
        tier_label = {0: "scrolls", 1: "Scribal Archive", 2: "Great Library", 3: "Grand Citadel Archive"}.get(
            prev_level, "Archive"
        )
        lost_labels = ", ".join(TECH_CATALOG[t].label for t in lost_here) if lost_here else "local historical records"
        emit(
            "ARCHIVE_BURNED",
            9,
            f"The {tier_label} of {s.name} burned during {cause}, destroying {lost_labels}!",
            actor_ids or ([s.ruler_id] if s.ruler_id else []),
            s.id,
        )

    # Silver Harpers covert hook: smuggle endangered scrolls to another cell before extinction check!
    from simworld.shadow_orders import harper_rescue_archive_tech

    harper_rescue_archive_tech(world, s, lost_here, rng, emit, recompute_settlement_derived_stats)

    # Check if any stripped tech is now extinct across ALL living settlements!
    check_global_tech_extinction(world, lost_here, s, cause, emit)
    return lost_here


def check_global_tech_extinction(
    world: World,
    candidate_techs: list[str],
    origin_settlement: Settlement,
    cause: str,
    emit: EmitFn,
) -> list[str]:
    """Emit TECH_LOST (impact 10) for any tech no longer held by any living settlement."""
    if not candidate_techs:
        return []

    surviving_techs: set[str] = set()
    for st in world.living_settlements():
        surviving_techs.update(st.known_techs)

    newly_lost: list[str] = []
    region = world.regions[origin_settlement.region_id]
    for tid in candidate_techs:
        if tid not in surviving_techs and tid not in world.lost_techs:
            world.lost_techs.add(tid)
            region.buried_techs.add(tid)
            newly_lost.append(tid)
            spec = TECH_CATALOG[tid]
            emit(
                "TECH_LOST",
                10,
                f"CIVILIZATION REGRESSION: With the ruin of {origin_settlement.name} ({cause}), "
                f"the knowledge of {spec.label} vanished from the continent!",
                [origin_settlement.ruler_id] if origin_settlement.ruler_id else [],
                origin_settlement.id,
            )
    return newly_lost
