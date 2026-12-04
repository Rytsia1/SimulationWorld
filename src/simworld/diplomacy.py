"""Faction Diplomacy Matrix (-100..+100), Alliances, Truces, and Internal House Politics."""

from __future__ import annotations

import math
import random
from typing import Callable

from simworld.models import (
    Character,
    DiplomacyRelation,
    DiplomacyStatus,
    Faction,
    FactionTier,
    Settlement,
    World,
)
from simworld.races import get_race_spec
from simworld.worldgen import clamp

IDEOLOGIES: tuple[str, ...] = (
    "Flamebound",
    "Archivist",
    "Mercantile",
    "Expansionist",
    "Traditionalist",
)

CLASHING_IDEOLOGIES: set[tuple[str, str]] = {
    ("Archivist", "Expansionist"),
    ("Expansionist", "Archivist"),
    ("Flamebound", "Traditionalist"),
    ("Traditionalist", "Flamebound"),
    ("Mercantile", "Expansionist"),
    ("Expansionist", "Mercantile"),
}

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]


def rel_key(fa: int, fb: int) -> tuple[int, int]:
    return (fa, fb) if fa < fb else (fb, fa)


def get_or_create_relation(world: World, fa: int, fb: int) -> DiplomacyRelation:
    key = rel_key(fa, fb)
    rel = world.diplomacy.get(key)
    if rel is None:
        init_score = 0.0
        fac_a = world.factions.get(key[0])
        fac_b = world.factions.get(key[1])
        if fac_a and fac_b:
            sp_a = get_race_spec(fac_a.subrace_id)
            sp_b = get_race_spec(fac_b.subrace_id)
            # High Elf initial distrust toward short-lived races
            if sp_a.has_trait("short_lived_penalty") and sp_b.lifespan_max < 150:
                init_score -= 22.0
            if sp_b.has_trait("short_lived_penalty") and sp_a.lifespan_max < 150:
                init_score -= 22.0
            # Half-Elf & Metallic Dragonborn natural goodwill
            if sp_a.has_trait("diplomacy_mastery") or sp_b.has_trait("diplomacy_mastery"):
                init_score += 14.0
            if sp_a.has_trait("metallic_diplomacy") or sp_b.has_trait("metallic_diplomacy"):
                init_score += 8.0
            if sp_a.has_trait("isolationist") or sp_b.has_trait("isolationist"):
                init_score -= 10.0
        rel = DiplomacyRelation(
            faction_a=key[0],
            faction_b=key[1],
            score=round(clamp(init_score, -100.0, 100.0), 2),
            status=DiplomacyStatus.NEUTRAL,
        )
        world.diplomacy[key] = rel
    return rel


def format_faction_name(capital_name: str, ruling_house: str, tier: FactionTier) -> str:
    if tier == FactionTier.EMPIRE:
        return f"{ruling_house} Empire"
    if tier == FactionTier.KINGDOM:
        return f"Kingdom of {capital_name}"
    return f"Free City of {capital_name}"


def create_faction_for_settlement(
    world: World,
    settlement: Settlement,
    ruler: Character,
    rng: random.Random,
) -> Faction:
    fid = world.allocate_faction_id()
    spec = get_race_spec(settlement.subrace_id)
    ideology = spec.ideology_bias if rng.random() < 0.68 else rng.choice(IDEOLOGIES)
    tier = FactionTier.CITY_STATE
    faction = Faction(
        id=fid,
        name=format_faction_name(settlement.name, ruler.house, tier),
        ruling_house=ruler.house,
        capital_settlement_id=settlement.id,
        ruler_id=ruler.id,
        ideology=ideology,
        founded_year=world.year,
        race=spec.race,
        subrace_id=spec.id,
        tier=tier,
        alive=True,
    )
    world.factions[fid] = faction
    settlement.faction_id = fid
    return faction


def sync_factions_and_tiers(world: World, emit: EmitFn) -> None:
    """Keep Faction capitals, ruling houses, and City-State / Kingdom / Empire tiers synced."""
    by_faction: dict[int, list[Settlement]] = {}
    for s in world.living_settlements():
        by_faction.setdefault(s.faction_id, []).append(s)

    for faction in list(world.factions.values()):
        if not faction.alive:
            continue
        towns = by_faction.get(faction.id, [])
        if not towns:
            faction.alive = False
            faction.collapsed_year = world.year
            emit(
                "FACTION_COLLAPSED",
                7,
                f"The {faction.name} collapsed after losing its last settlement.",
                [faction.ruler_id] if faction.ruler_id else [],
                None,
            )
            continue

        # Ensure capital is alive
        cap = world.settlements.get(faction.capital_settlement_id)
        if not cap or not cap.alive or cap.faction_id != faction.id:
            cap = max(towns, key=lambda st: (st.population, -st.id))
            faction.capital_settlement_id = cap.id

        if cap.ruler_id is not None:
            cap_ruler = world.characters.get(cap.ruler_id)
            if cap_ruler and cap_ruler.alive:
                faction.ruler_id = cap_ruler.id
                faction.ruling_house = cap_ruler.house

        # Promote/demote political tier based on territory size
        new_tier = (
            FactionTier.EMPIRE
            if len(towns) >= 5
            else (FactionTier.KINGDOM if len(towns) >= 2 else FactionTier.CITY_STATE)
        )
        if new_tier != faction.tier:
            old_name = faction.name
            faction.tier = new_tier
            faction.name = format_faction_name(cap.name, faction.ruling_house, new_tier)
            if new_tier in (FactionTier.KINGDOM, FactionTier.EMPIRE):
                emit(
                    "REALM_ELEVATED",
                    7 if new_tier == FactionTier.EMPIRE else 6,
                    f"{old_name} unified {len(towns)} settlements and proclaimed the {faction.name}!",
                    [faction.ruler_id] if faction.ruler_id else [],
                    cap.id,
                )


def _faction_power(world: World, faction: Faction) -> float:
    towns = world.faction_settlements(faction.id)
    if not towns:
        return 0.0
    pop = sum(s.population for s in towns)
    avg_tech = sum(s.tech_level for s in towns) / len(towns)
    dragon_mult = 1.65 if faction.ruling_house in world.dragonbond_houses else 1.0
    return pop * (1.0 + 0.14 * avg_tech) * dragon_mult


def _min_faction_distance(world: World, fa_id: int, fb_id: int) -> float:
    ta = world.faction_settlements(fa_id)
    tb = world.faction_settlements(fb_id)
    if not ta or not tb:
        return 100.0
    best = 140.0
    for a in ta:
        for b in tb:
            d = math.hypot(a.x - b.x, a.y - b.y)
            if d < best:
                best = d
    return best


def step_diplomacy_phase(world: World, rng: random.Random, emit: EmitFn) -> None:
    """Update bilateral diplomacy scores (-100..+100), expire truces, and form/break alliances."""
    factions = sorted(world.living_factions(), key=lambda f: f.id)
    if len(factions) < 2:
        return

    powers = {f.id: _faction_power(world, f) for f in factions}
    max_power = max(powers.values(), default=1.0)
    hegemon_id = max(powers, key=lambda fid: powers[fid])
    danger_factions = {
        f.id for f in factions if any(s.is_danger_zone for s in world.faction_settlements(f.id))
    }

    for i in range(len(factions)):
        fa = factions[i]
        ra = world.characters.get(fa.ruler_id) if fa.ruler_id else None
        for j in range(i + 1, len(factions)):
            fb = factions[j]
            rb = world.characters.get(fb.ruler_id) if fb.ruler_id else None
            rel = get_or_create_relation(world, fa.id, fb.id)

            # 1. Truce expiration
            if rel.status == DiplomacyStatus.TRUCE and world.year >= rel.truce_until_year:
                rel.status = DiplomacyStatus.NEUTRAL

            if rel.status == DiplomacyStatus.AT_WAR:
                rel.score = clamp(rel.score - 2.0, -100.0, 100.0)
                continue

            # 2. Compute annual relation drift
            dist = _min_faction_distance(world, fa.id, fb.id)
            avg_emp = 0.5 * ((ra.trait("empathy") if ra else 0.5) + (rb.trait("empathy") if rb else 0.5))
            avg_cun = 0.5 * ((ra.trait("cunning") if ra else 0.5) + (rb.trait("cunning") if rb else 0.5))
            max_amb = max((ra.trait("ambition") if ra else 0.5), (rb.trait("ambition") if rb else 0.5))

            drift = 0.0
            # Geographic border friction (scaled to map_width, e.g. 22 tiles on 60x60)
            friction_dist = world.map_width * 0.36
            if dist < friction_dist:
                drift -= (1.5 - avg_emp * 0.9) * ((friction_dist - dist) / friction_dist)
            # Maritime COASTAL trade synergy fosters diplomatic goodwill
            if any(s.biome.value == "COASTAL" for s in world.faction_settlements(fa.id)) and any(
                s.biome.value == "COASTAL" for s in world.faction_settlements(fb.id)
            ):
                drift += 0.55
            # Ideology alignment / clash
            if fa.ideology == fb.ideology:
                drift += 0.9
            elif (fa.ideology, fb.ideology) in CLASHING_IDEOLOGIES:
                drift -= 1.25
            # Shared global dragon threat solidarity
            if fa.id in danger_factions and fb.id in danger_factions:
                drift += 1.15
            # Balance-of-power solidarity against a dominant hegemon
            if fa.id != hegemon_id and fb.id != hegemon_id and max_power > 2.2 * max(powers[fa.id], powers[fb.id], 1.0):
                drift += 1.1 * (0.5 + avg_cun)

            # Ruler traits, racial diplomacy biases & long-memory grudge decay
            sp_a = get_race_spec(fa.subrace_id)
            sp_b = get_race_spec(fb.subrace_id)
            if sp_a.has_trait("diplomacy_mastery") or sp_b.has_trait("diplomacy_mastery"):
                drift += 1.25
            if sp_a.has_trait("metallic_diplomacy") or sp_b.has_trait("metallic_diplomacy"):
                drift += 0.75
            if sp_a.has_trait("isolationist") or sp_b.has_trait("isolationist"):
                drift -= 0.70

            drift += 1.45 * (avg_emp - 0.45) - 1.55 * (max_amb - 0.50)
            if rel.grudge > 0.0:
                long_mem = sp_a.has_trait("long_memory") or sp_b.has_trait("long_memory")
                drift -= min(1.8 if long_mem else 1.5, rel.grudge * 0.06)
                rel.grudge = max(0.0, rel.grudge - (0.035 if long_mem else 0.15))

            # Mean reversion gentle pull + deterministic noise
            drift += -0.012 * rel.score + rng.uniform(-1.3, 1.3)
            rel.score = round(clamp(rel.score + drift, -100.0, 100.0), 2)

            # 3. Alliance formation (empathy/cunning, shared threat, or Half-Elf/Metallic bonus)
            if rel.status == DiplomacyStatus.NEUTRAL and rel.score >= 36.0:
                diplo_bonus = (0.14 if (sp_a.has_trait("diplomacy_mastery") or sp_b.has_trait("diplomacy_mastery")) else 0.0)
                diplo_bonus += (0.08 if (sp_a.has_trait("metallic_diplomacy") or sp_b.has_trait("metallic_diplomacy")) else 0.0)
                diplo_penalty = (0.12 if (sp_a.has_trait("isolationist") or sp_b.has_trait("isolationist")) else 0.0)
                ally_chance = clamp(
                    0.08 + 0.22 * avg_emp + 0.16 * avg_cun + (rel.score - 36.0) * 0.008 + diplo_bonus - diplo_penalty,
                    0.04,
                    0.56,
                )
                if rng.random() < ally_chance:
                    rel.status = DiplomacyStatus.ALLIED
                    rel.score = min(100.0, rel.score + 12.0)
                    _sync_settlement_ally_links(world, fa.id, fb.id, add=True)
                    emit(
                        "ALLIANCE_FORMED",
                        6 if (fa.tier != FactionTier.CITY_STATE or fb.tier != FactionTier.CITY_STATE) else 5,
                        f"{fa.name} (House {fa.ruling_house}) and {fb.name} (House {fb.ruling_house}) signed a mutual defense alliance.",
                        [cid for cid in (fa.ruler_id, fb.ruler_id) if cid is not None],
                        fa.capital_settlement_id,
                    )

            # 4. Alliance dissolution / betrayal
            elif rel.status == DiplomacyStatus.ALLIED:
                betrayal = max_amb > 0.78 and rel.score < 28.0 and rng.random() < 0.06
                decay_break = rel.score < 10.0 and rng.random() < 0.35
                if betrayal or decay_break:
                    rel.status = DiplomacyStatus.NEUTRAL
                    rel.score = clamp(rel.score - (28.0 if betrayal else 15.0), -100.0, 100.0)
                    rel.grudge += 18.0 if betrayal else 8.0
                    _sync_settlement_ally_links(world, fa.id, fb.id, add=False)
                    reason = "ambitious betrayal" if betrayal else "estrangement and border friction"
                    emit(
                        "ALLIANCE_BROKEN",
                        6,
                        f"The alliance between {fa.name} and {fb.name} collapsed due to {reason}.",
                        [cid for cid in (fa.ruler_id, fb.ruler_id) if cid is not None],
                        fa.capital_settlement_id,
                    )


def _sync_settlement_ally_links(world: World, fa_id: int, fb_id: int, add: bool) -> None:
    ta = world.faction_settlements(fa_id)
    tb = world.faction_settlements(fb_id)
    for a in ta:
        for b in tb:
            if add:
                a.allies.add(b.id)
                b.allies.add(a.id)
            else:
                a.allies.discard(b.id)
                b.allies.discard(a.id)


def step_internal_politics(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    declare_war_fn: Callable[[World, Faction, Faction, str, random.Random, EmitFn], None],
) -> None:
    """
    Internal House politics inside multi-settlement Kingdoms & Empires:
    ambitious governors from rival or cadet Houses can launch coups or secede into civil war.
    """
    for faction in sorted(world.living_factions(), key=lambda f: f.id):
        towns = world.faction_settlements(faction.id)
        if len(towns) < 2:
            continue

        cap_ruler = world.characters.get(faction.ruler_id) if faction.ruler_id else None
        is_bonded_crown = faction.ruling_house in world.dragonbond_houses

        for s in towns:
            if s.id == faction.capital_settlement_id or s.ruler_id is None:
                continue
            gov = world.characters.get(s.ruler_id)
            if not gov or not gov.alive:
                continue

            is_rival_house = gov.house != faction.ruling_house
            if not is_rival_house and len(towns) < 4:
                continue

            ambition_pressure = (
                gov.trait("ambition") * 0.55
                + gov.trait("cunning") * 0.35
                - gov.trait("empathy") * 0.35
                + (0.20 if is_rival_house else 0.0)
                - (0.18 if is_bonded_crown else 0.0)
            )
            if ambition_pressure < 0.42:
                continue

            # Keep internal upheavals dramatic but rare; Dragonborn clan_loyalty strongly stabilizes realms
            fac_spec = get_race_spec(faction.subrace_id)
            loyalty_mult = 0.40 if fac_spec.has_trait("clan_loyalty") else 1.0
            trigger_prob = clamp((ambition_pressure - 0.38) * 0.032 * loyalty_mult, 0.002, 0.024)
            if rng.random() > trigger_prob:
                continue

            # Decide between Dynastic Coup (high cunning) vs Secession Civil War
            if is_rival_house and gov.trait("cunning") > gov.trait("courage") and rng.random() < 0.42:
                old_house = faction.ruling_house
                faction.ruling_house = gov.house
                faction.ruler_id = gov.id
                faction.capital_settlement_id = s.id
                faction.name = format_faction_name(s.name, gov.house, faction.tier)
                emit(
                    "DYNASTIC_COUP",
                    8,
                    f"INTERNAL COUP: Governor {gov.name} of House {gov.house} seized the crown of the "
                    f"{faction.name} from House {old_house}!",
                    [cid for cid in (gov.id, cap_ruler.id if cap_ruler else None) if cid],
                    s.id,
                )
                break
            else:
                # Secession: break away as an independent rival Faction and ignite a Civil War!
                rebel_faction = create_faction_for_settlement(world, s, gov, rng)
                rel = get_or_create_relation(world, faction.id, rebel_faction.id)
                rel.score = -85.0
                rel.grudge = 35.0
                emit(
                    "CIVIL_WAR_SECESSION",
                    8,
                    f"CIVIL WAR: {gov.name} of House {gov.house} broke {s.name} away from the {faction.name}, "
                    f"proclaiming the {rebel_faction.name}!",
                    [cid for cid in (gov.id, cap_ruler.id if cap_ruler else None) if cid],
                    s.id,
                )
                declare_war_fn(world, faction, rebel_faction, "secession", rng, emit)
                break
