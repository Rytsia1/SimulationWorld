"""Faction Diplomacy Matrix (-100..+100), Alliances, Truces, and Internal House Politics."""

from __future__ import annotations

import json
import math
import random
from pathlib import Path
from typing import Callable

from simworld.artifacts import get_faction_artifact_diplomacy_bonus
from simworld.abilities import class_bonus, skill_bonus
from simworld.pantheon import get_faction_dominant_faith, get_faction_faith_diplomacy_offset
from simworld.maritime import faction_continents, in_contact, launch_journey
from simworld.models import (
    Biome,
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


def _load_diplomacy_matrix() -> dict[str, dict[str, float]]:
    path = Path(__file__).with_name("diplomacy_matrix.json")
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {
        g1: {g2: float(val) for g2, val in row.items()}
        for g1, row in raw["matrix"].items()
    }


BASE_DIPLOMACY_MATRIX: dict[str, dict[str, float]] = _load_diplomacy_matrix()


_DIPLO_GROUP_CACHE: dict[str, str] = {}


def get_diplomacy_group(subrace_id: str) -> str:
    """Map a subrace_id onto one of the 12 diplomacy matrix groups (cached O(1))."""
    cached = _DIPLO_GROUP_CACHE.get(subrace_id)
    if cached is not None:
        return cached
    sid = (subrace_id or "").lower()
    if sid == "devil":
        res = "Devil"
    elif sid == "demon":
        res = "Demon"
    else:
        spec = get_race_spec(subrace_id)
        if spec.id == "dark_elf":
            res = "Dark_Elf"
        elif spec.race == "Elf":
            res = "Elf_HW"
        elif spec.race == "Dwarf":
            res = "Dwarf"
        elif spec.race == "Dragonborn":
            res = "Dragonborn_Metallic" if spec.alignment_group == "Metallic" else "Dragonborn_Chromatic"
        elif spec.race == "Halfling":
            res = "Halfling"
        elif spec.race == "Half-Elf":
            res = "Half_Elf"
        elif spec.race == "Half-Orc":
            res = "Half_Orc"
        elif spec.race == "Tiefling":
            res = "Tiefling"
        elif spec.race == "Aasimar":
            res = "Aasimar"
        else:
            res = "Human"
    _DIPLO_GROUP_CACHE[subrace_id] = res
    return res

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


def compute_initial_relation_score(
    world: World,
    fac_a: Faction,
    fac_b: Faction,
    towns_by_fid: dict[int, list[Settlement]] | None = None,
) -> float:
    """Compute initial bilateral score from the 12x12 Base Matrix + Sub-race & Tiefling Redemption Offsets."""
    grp_a = get_diplomacy_group(fac_a.subrace_id)
    grp_b = get_diplomacy_group(fac_b.subrace_id)
    score = BASE_DIPLOMACY_MATRIX.get(grp_a, {}).get(grp_b, 0.0)

    # Demon (HARD_LOCKED): -100 to all mortals & Devils, -50 among rival Demons
    if grp_a == "Demon" or grp_b == "Demon":
        return -50.0 if (grp_a == "Demon" and grp_b == "Demon") else -100.0

    # Devil (NEGOTIABLE_EVIL): exact 12x12 matrix baseline without mortal sub-race offsets
    if grp_a == "Devil" or grp_b == "Devil":
        return round(clamp(score, -100.0, 100.0), 2)

    # Tiefling per-faction Stigma Decay: +25 permanent bonus with all mortal races once redeemed
    if (grp_a == "Tiefling" and fac_a.stigma_cleared and grp_b != "Tiefling") or (
        grp_b == "Tiefling" and fac_b.stigma_cleared and grp_a != "Tiefling"
    ):
        score += 25.0

    towns_a = towns_by_fid.get(fac_a.id, []) if towns_by_fid is not None else world.faction_settlements(fac_a.id)
    towns_b = towns_by_fid.get(fac_b.id, []) if towns_by_fid is not None else world.faction_settlements(fac_b.id)
    avg_tech_a = sum(s.tech_level for s in towns_a) / len(towns_a) if towns_a else 1.0
    avg_tech_b = sum(s.tech_level for s in towns_b) / len(towns_b) if towns_b else 1.0

    # 1. High Elf: -15 vs short-lived races (Human, Half-Orc, Dragonborn), +10 vs high tech
    if fac_a.subrace_id == "high_elf":
        if grp_b in ("Human", "Half_Orc", "Dragonborn_Metallic", "Dragonborn_Chromatic"):
            score -= 15.0
        if avg_tech_b >= 4.0:
            score += 10.0
    if fac_b.subrace_id == "high_elf":
        if grp_a in ("Human", "Half_Orc", "Dragonborn_Metallic", "Dragonborn_Chromatic"):
            score -= 15.0
        if avg_tech_a >= 4.0:
            score += 10.0

    # 2. Wood Elf: -10 vs any faction expanding into FOREST settlements near them
    if fac_a.subrace_id == "wood_elf" and grp_b != "Elf_HW":
        if any(s.biome == Biome.FOREST for s in towns_b) and _min_faction_distance(world, fac_a.id, fac_b.id, towns_by_fid) <= 28.0:
            score -= 10.0
    if fac_b.subrace_id == "wood_elf" and grp_a != "Elf_HW":
        if any(s.biome == Biome.FOREST for s in towns_a) and _min_faction_distance(world, fac_a.id, fac_b.id, towns_by_fid) <= 28.0:
            score -= 10.0

    # 3. Mountain Dwarf: -15 vs all other races (isolationist), +10 extra vs fellow Dwarf
    if fac_a.subrace_id == "mountain_dwarf":
        score += 10.0 if grp_b == "Dwarf" else -15.0
    if fac_b.subrace_id == "mountain_dwarf":
        score += 10.0 if grp_a == "Dwarf" else -15.0

    # 4. Hill Dwarf: +15 vs Human and Halfling (surface trade focus)
    if fac_a.subrace_id == "hill_dwarf" and grp_b in ("Human", "Halfling"):
        score += 15.0
    if fac_b.subrace_id == "hill_dwarf" and grp_a in ("Human", "Halfling"):
        score += 15.0

    # 5. Lightfoot Halfling: +10 vs any COASTAL faction (nomadic sea trade)
    if fac_a.subrace_id == "lightfoot_halfling" and any(s.biome == Biome.COASTAL for s in towns_b):
        score += 10.0
    if fac_b.subrace_id == "lightfoot_halfling" and any(s.biome == Biome.COASTAL for s in towns_a):
        score += 10.0

    return round(clamp(score, -100.0, 100.0), 2)


def get_or_create_relation(world: World, fa: int, fb: int) -> DiplomacyRelation:
    key = rel_key(fa, fb)
    rel = world.diplomacy.get(key)
    if rel is None:
        init_score = 0.0
        init_status = DiplomacyStatus.NEUTRAL
        init_grudge = 0.0
        fac_a = world.factions.get(key[0])
        fac_b = world.factions.get(key[1])
        if fac_a and fac_b:
            init_score = compute_initial_relation_score(world, fac_a, fac_b)
            grp_a = get_diplomacy_group(fac_a.subrace_id)
            grp_b = get_diplomacy_group(fac_b.subrace_id)
            if (grp_a == "Demon") ^ (grp_b == "Demon"):
                init_status = DiplomacyStatus.AT_WAR
                init_grudge = 100.0
        rel = DiplomacyRelation(
            faction_a=key[0],
            faction_b=key[1],
            score=init_score,
            status=init_status,
            grudge=init_grudge,
        )
        world.diplomacy[key] = rel
    return rel


def format_faction_name(capital_name: str, ruling_house: str, tier: FactionTier) -> str:
    if tier == FactionTier.EMPIRE:
        return f"{ruling_house} Empire"
    if tier == FactionTier.KINGDOM:
        return f"Kingdom of {capital_name}"
    if tier == FactionTier.MERCHANT_REPUBLIC:
        return f"Merchant Republic of {capital_name}"
    if tier == FactionTier.TRIBAL_CONFEDERATION:
        return f"{ruling_house} Tribal Confederation"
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
        if not faction.alive or faction.is_planar:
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

        # Promote/demote political tier across all 5 polities gated by CivilizationValidator (Steps 5.4 & 5.6)
        from simworld.civilizations import evaluate_faction_polity

        new_tier, new_gov, _issues = evaluate_faction_polity(world, faction, towns)
        faction.government_type = new_gov
        faction.civilization_valid = True
        if new_tier != faction.tier:
            old_name = faction.name
            faction.tier = new_tier
            faction.name = format_faction_name(cap.name, faction.ruling_house, new_tier)
            if new_tier in (
                FactionTier.TRIBAL_CONFEDERATION,
                FactionTier.MERCHANT_REPUBLIC,
                FactionTier.KINGDOM,
                FactionTier.EMPIRE,
            ):
                emit(
                    "REALM_ELEVATED",
                    7 if new_tier == FactionTier.EMPIRE else 6,
                    f"{old_name} organized {len(towns)} settlements as the {faction.name} ({new_gov})!",
                    [faction.ruler_id] if faction.ruler_id else [],
                    cap.id,
                )


def _faction_power(
    world: World,
    faction: Faction,
    towns_by_fid: dict[int, list[Settlement]] | None = None,
) -> float:
    towns = towns_by_fid.get(faction.id, []) if towns_by_fid is not None else world.faction_settlements(faction.id)
    if not towns:
        return 0.0
    pop = sum(s.population for s in towns)
    avg_tech = sum(s.tech_level for s in towns) / len(towns)
    dragon_mult = 1.65 if faction.ruling_house in world.dragonbond_houses else 1.0
    return pop * (1.0 + 0.14 * avg_tech) * dragon_mult


def _min_faction_distance(
    world: World,
    fa_id: int,
    fb_id: int,
    towns_by_fid: dict[int, list[Settlement]] | None = None,
) -> float:
    ta = towns_by_fid.get(fa_id, []) if towns_by_fid is not None else world.faction_settlements(fa_id)
    tb = towns_by_fid.get(fb_id, []) if towns_by_fid is not None else world.faction_settlements(fb_id)
    if not ta or not tb:
        return 100.0
    best_sq = 19600.0
    for a in ta:
        ax, ay = a.x, a.y
        for b in tb:
            dx = ax - b.x
            dy = ay - b.y
            d2 = dx * dx + dy * dy
            if d2 < best_sq:
                best_sq = d2
    return math.sqrt(best_sq)


def _grudge_decay_rate(subrace_id: str) -> float:
    """Human & Half-Orc forget grudges rapidly (+2/yr); Elf & Dwarf remember for centuries (+0.2/yr)."""
    spec = get_race_spec(subrace_id)
    if spec.race in ("Human", "Half-Orc"):
        return 2.0
    if spec.race in ("Elf", "Dwarf"):
        return 0.2
    return 0.8


def apply_common_threat_boost(
    world: World,
    affected_faction_ids: set[int],
    threat_name: str,
    emit: EmitFn,
) -> None:
    """
    Common Threat mechanic: when a global disaster (Dragon Migration, Plague, Ash Winter) strikes
    multiple factions simultaneously, grant a +20 relation boost (max 1x per 30-year cycle per pair).
    """
    fids = sorted(
        fid
        for fid in affected_faction_ids
        if fid in world.factions and world.factions[fid].alive and not world.factions[fid].is_planar
    )
    if len(fids) < 2:
        return

    for i in range(len(fids)):
        for j in range(i + 1, len(fids)):
            rel = get_or_create_relation(world, fids[i], fids[j])
            if rel.status == DiplomacyStatus.AT_WAR:
                continue
            if world.year - rel.last_common_threat_year < 30:
                continue
            rel.last_common_threat_year = world.year
            prev_score = rel.score
            rel.score = round(clamp(rel.score + 20.0, -100.0, 100.0), 2)
            # Log notable diplomatic thaws caused by shared crisis
            if prev_score < 0.0 <= rel.score:
                fa = world.factions[fids[i]]
                fb = world.factions[fids[j]]
                emit(
                    "COMMON_THREAT_THAW",
                    6,
                    f"Shared survival against {threat_name} thawed relations between {fa.name} and {fb.name} (+20).",
                    [cid for cid in (fa.ruler_id, fb.ruler_id) if cid is not None],
                    fa.capital_settlement_id,
                )


def step_diplomacy_phase(world: World, rng: random.Random, emit: EmitFn) -> None:
    """Update bilateral diplomacy scores (-100..+100), mediate via Half-Elves, and form/break alliances."""
    factions = sorted(world.living_factions(), key=lambda f: f.id)
    if len(factions) < 2:
        return

    towns_by_fid: dict[int, list[Settlement]] = {}
    for s in world.living_settlements():
        towns_by_fid.setdefault(s.faction_id, []).append(s)

    powers = {f.id: _faction_power(world, f, towns_by_fid) for f in factions}
    max_power = max(powers.values(), default=1.0)
    hegemon_id = max(powers, key=lambda fid: powers[fid])
    danger_factions = {
        f.id for f in factions if any(s.is_danger_zone for s in towns_by_fid.get(f.id, ()))
    }

    # Precompute Half-Elf mediation pairs: any (A, B) both ALLIED with the same Half-Elf faction
    mediated_pairs: dict[tuple[int, int], Faction] = {}
    for he_fac in factions:
        if he_fac.race != "Half-Elf":
            continue
        allied_ids = [
            other.id
            for other in factions
            if other.id != he_fac.id
            and get_or_create_relation(world, he_fac.id, other.id).status == DiplomacyStatus.ALLIED
        ]
        for x in range(len(allied_ids)):
            for y in range(x + 1, len(allied_ids)):
                mediated_pairs.setdefault(rel_key(allied_ids[x], allied_ids[y]), he_fac)

    # Precompute per-faction attributes once before the O(F^2) bilateral loop
    faction_biomes: dict[int, set[Biome]] = {}
    fac_specs: dict[int, object] = {}
    fac_groups: dict[int, str] = {}
    fac_avg_tech: dict[int, float] = {}
    fac_grudge_rate: dict[int, float] = {}
    fac_traits: dict[int, tuple[float, float, float]] = {}
    fac_cls_diplo: dict[int, float] = {}
    fac_art_diplo: dict[int, float] = {}
    fac_faiths: dict[int, tuple[str | None, str | None, bool]] = {}
    fac_flags: dict[int, tuple[bool, bool, bool]] = {}  # (diplomacy_mastery, metallic_diplomacy, isolationist)
    fac_centroids: dict[int, tuple[float, float] | None] = {}

    fac_conts: dict[int, set[int]] = {f.id: faction_continents(world, f.id) for f in factions}
    for f in factions:
        fid = f.id
        ftowns = towns_by_fid.get(fid, ())
        faction_biomes[fid] = {s.biome for s in ftowns}
        fac_avg_tech[fid] = sum(s.tech_level for s in ftowns) / len(ftowns) if ftowns else 1.0
        fac_centroids[fid] = (
            (sum(s.x for s in ftowns) / len(ftowns), sum(s.y for s in ftowns) / len(ftowns))
            if ftowns
            else None
        )
        sp = get_race_spec(f.subrace_id)
        fac_specs[fid] = sp
        fac_groups[fid] = get_diplomacy_group(f.subrace_id)
        fac_grudge_rate[fid] = _grudge_decay_rate(f.subrace_id)
        fac_flags[fid] = (
            sp.has_trait("diplomacy_mastery"),
            sp.has_trait("metallic_diplomacy"),
            sp.has_trait("isolationist"),
        )
        r = world.characters.get(f.ruler_id) if f.ruler_id else None
        if r is not None:
            rt = r.traits
            fac_traits[fid] = (rt.get("ambition", 0.5), rt.get("empathy", 0.5), rt.get("cunning", 0.5))
            fac_cls_diplo[fid] = class_bonus(r, "diplomacy") + 0.015 * skill_bonus(r, "Persuasion")
        else:
            fac_traits[fid] = (0.5, 0.5, 0.5)
            fac_cls_diplo[fid] = 0.0
        fac_art_diplo[fid] = get_faction_artifact_diplomacy_bonus(world, fid)
        fac_faiths[fid] = get_faction_dominant_faith(world, fid)

    friction_dist = world.map_width * 0.36
    friction_dist_shared = friction_dist * 1.25
    cur_year = world.year
    diplomacy_map = world.diplomacy
    trade_diplo_map: dict[tuple[int, int], float] = {}
    if world.trade_routes:
        from simworld.trade import get_faction_pair_trade_diplomacy_map

        trade_diplo_map = get_faction_pair_trade_diplomacy_map(world)
    house_diplo_fn = None
    if world.noble_houses:
        from simworld.nobility import get_house_diplomacy_offset

        house_diplo_fn = get_house_diplomacy_offset
    culture_diplo_fn = None
    if world.cultures:
        from simworld.cultures import get_culture_diplomacy_offset

        culture_diplo_fn = get_culture_diplomacy_offset

    for i in range(len(factions)):
        fa = factions[i]
        fa_id = fa.id
        amb_a, emp_a, cun_a = fac_traits[fa_id]
        biomes_a = faction_biomes[fa_id]
        dm_a, md_a, iso_a = fac_flags[fa_id]
        grp_a = fac_groups[fa_id]
        base_row_a = BASE_DIPLOMACY_MATRIX.get(grp_a, {})
        tech_a = fac_avg_tech[fa_id]
        has_forest_a = Biome.FOREST in biomes_a
        has_coastal_a = Biome.COASTAL in biomes_a
        decay_a = fac_grudge_rate[fa_id]
        sub_a = fa.subrace_id

        for j in range(i + 1, len(factions)):
            fb = factions[j]
            fb_id = fb.id
            key = (fa_id, fb_id) if fa_id < fb_id else (fb_id, fa_id)
            # Realms with no contact (separate continents, nobody has sailed) don't know each other yet.
            if fa.race != "Demon" and fb.race != "Demon" and not in_contact(world, fa_id, fb_id):
                continue
            rel = diplomacy_map.get(key)
            if rel is None:
                rel = get_or_create_relation(world, fa_id, fb_id)

            if fa.race == "Demon" or fb.race == "Demon":
                rel.score = -50.0 if (fa.race == "Demon" and fb.race == "Demon") else -100.0
                if fa.race != fb.race:
                    rel.status = DiplomacyStatus.AT_WAR
                    rel.grudge = 100.0
                continue

            if rel.status == DiplomacyStatus.VASSAL:
                continue

            # 1. Truce expiration
            if rel.status == DiplomacyStatus.TRUCE and cur_year >= rel.truce_until_year:
                rel.status = DiplomacyStatus.NEUTRAL

            if rel.status == DiplomacyStatus.AT_WAR:
                rel.score = max(-100.0, rel.score - 2.0)
                continue

            # 2. Compute annual relation drift (fast centroid distance)
            ca = fac_centroids[fa_id]
            cb = fac_centroids[fb_id]
            if ca is not None and cb is not None:
                dx = ca[0] - cb[0]
                dy = ca[1] - cb[1]
                dist = math.sqrt(dx * dx + dy * dy)
            else:
                dist = 100.0
            overseas = not (fac_conts[fa_id] & fac_conts[fb_id])
            amb_b, emp_b, cun_b = fac_traits[fb_id]
            avg_emp = 0.5 * (emp_a + emp_b)
            avg_cun = 0.5 * (cun_a + cun_b)
            max_amb = amb_a if amb_a >= amb_b else amb_b
            biomes_b = faction_biomes[fb_id]

            drift = 0.0
            # Border Friction (-1 to -3 per year when sharing a biome border / close frontier, amplified by high ambition)
            shared_biome = bool(biomes_a & biomes_b)
            if not overseas and (dist < friction_dist or (shared_biome and dist < friction_dist_shared)):
                amb_factor = clamp(0.5 * (amb_a + amb_b), 0.2, 1.0)
                friction_mag = 1.0 + 2.0 * amb_factor * (0.6 if shared_biome else 0.4)
                drift -= clamp(friction_mag - avg_emp * 0.6, 0.8, 3.0)

            # Maritime COASTAL trade synergy
            has_coastal_b = Biome.COASTAL in biomes_b
            if has_coastal_a and has_coastal_b:
                drift += 0.55

            # Ideology alignment / clash
            if fa.ideology == fb.ideology:
                drift += 0.85
            elif (fa.ideology, fb.ideology) in CLASHING_IDEOLOGIES:
                drift -= 1.20

            # Shared global dragon threat solidarity
            if fa_id in danger_factions and fb_id in danger_factions:
                drift += 0.90

            # Balance-of-power solidarity against a dominant hegemon
            if fa_id != hegemon_id and fb_id != hegemon_id and max_power > 2.2 * max(powers[fa_id], powers[fb_id], 1.0):
                drift += 1.05 * (0.5 + avg_cun)

            # Racial & ruler trait modifiers
            dm_b, md_b, iso_b = fac_flags[fb_id]
            has_dm = dm_a or dm_b
            has_md = md_a or md_b
            has_iso = iso_a or iso_b
            if has_dm:
                drift += 1.25
            if has_md:
                drift += 0.70
            if has_iso:
                drift -= 0.70

            faith_offset = get_faction_faith_diplomacy_offset(fac_faiths[fa_id], fac_faiths[fb_id])
            house_offset = (
                house_diplo_fn(world, fa.ruling_house, fb.ruling_house)
                if house_diplo_fn is not None
                else 0.0
            )
            culture_offset = (
                culture_diplo_fn(world, fa_id, fb_id)
                if culture_diplo_fn is not None
                else 0.0
            )
            drift += (
                1.35 * (avg_emp - 0.45)
                - 1.45 * (max_amb - 0.50)
                + 0.5 * (fac_cls_diplo[fa_id] + fac_cls_diplo[fb_id])
                + 0.5 * (fac_art_diplo[fa_id] + fac_art_diplo[fb_id])
                + trade_diplo_map.get(key, 0.0)
                + faith_offset * 0.04
                + house_offset * 0.04
                + culture_offset * 0.04
            )

            # 3. Grudge Decay (+2.0/yr for Human/Half-Orc; +0.2/yr for Elf/Dwarf)
            mediator = mediated_pairs.get(key)
            if rel.grudge > 0.0:
                decay_rate = decay_a if decay_a <= fac_grudge_rate[fb_id] else fac_grudge_rate[fb_id]
                if mediator is not None:
                    decay_rate *= 2.0
                recovered = rel.grudge if rel.grudge <= decay_rate else decay_rate
                rel.grudge = round(max(0.0, rel.grudge - recovered), 2)
                drift += recovered

            # 4. Half-Elf Diplomatic Mediation (+4/yr when allied to two mutually hostile factions)
            if mediator is not None and (rel.score < 0.0 or rel.grudge > 0.0):
                prev_s = rel.score
                drift += 4.0
                if prev_s < -5.0 and (cur_year - rel.last_mediation_log_year >= 40):
                    rel.last_mediation_log_year = cur_year
                    emit(
                        "DIPLOMATIC_MEDIATION",
                        6,
                        f"{mediator.name} (Half-Elf) mediated between hostile {fa.name} and {fb.name}, "
                        f"accelerating reconciliation.",
                        [cid for cid in (mediator.ruler_id, fa.ruler_id, fb.ruler_id) if cid is not None],
                        mediator.capital_settlement_id,
                    )

            # Fast exact baseline lookup reusing precomputed traits & dist
            grp_b = fac_groups[fb_id]
            sub_b = fb.subrace_id
            baseline = clamp(base_row_a.get(grp_b, 0.0) + faith_offset + house_offset + culture_offset, -100.0, 100.0)
            if (grp_a == "Tiefling" and fa.stigma_cleared and grp_b != "Tiefling") or (
                grp_b == "Tiefling" and fb.stigma_cleared and grp_a != "Tiefling"
            ):
                baseline += 25.0
            if sub_a == "high_elf":
                if grp_b in ("Human", "Half_Orc", "Dragonborn_Metallic", "Dragonborn_Chromatic"):
                    baseline -= 15.0
                if fac_avg_tech[fb_id] >= 4.0:
                    baseline += 10.0
            if sub_b == "high_elf":
                if grp_a in ("Human", "Half_Orc", "Dragonborn_Metallic", "Dragonborn_Chromatic"):
                    baseline -= 15.0
                if tech_a >= 4.0:
                    baseline += 10.0
            if sub_a == "wood_elf" and grp_b != "Elf_HW" and (Biome.FOREST in biomes_b) and dist <= 28.0:
                baseline -= 10.0
            if sub_b == "wood_elf" and grp_a != "Elf_HW" and has_forest_a and dist <= 28.0:
                baseline -= 10.0
            if sub_a == "mountain_dwarf":
                baseline += 10.0 if grp_b == "Dwarf" else -15.0
            if sub_b == "mountain_dwarf":
                baseline += 10.0 if grp_a == "Dwarf" else -15.0
            if sub_a == "hill_dwarf" and grp_b in ("Human", "Halfling"):
                baseline += 15.0
            if sub_b == "hill_dwarf" and grp_a in ("Human", "Halfling"):
                baseline += 15.0
            if sub_a == "lightfoot_halfling" and has_coastal_b:
                baseline += 10.0
            if sub_b == "lightfoot_halfling" and has_coastal_a:
                baseline += 10.0
            baseline = clamp(baseline, -100.0, 100.0)

            drift += (baseline - rel.score) * 0.015 + rng.uniform(-1.2, 1.2)
            if rel.has_embassy:
                drift += 0.4
            if overseas:
                drift *= _overseas_latency(world, fac_conts[fa_id], fac_conts[fb_id])
            rel.score = round(clamp(rel.score + drift, -100.0, 100.0), 2)

            # Embassies and trade pacts are proposals carried by envoys, never instant.
            if rel.status in (DiplomacyStatus.NEUTRAL, DiplomacyStatus.ALLIED) and cur_year - rel.last_envoy_year >= 15:
                if not rel.has_embassy and rel.score >= 10.0 and rng.random() < 0.04:
                    _send_envoy(world, fa, fb, rel, "EMBASSY")
                elif not rel.trade_pact and not rel.embargo and rel.score >= 20.0 and key in trade_diplo_map and rng.random() < 0.06:
                    _send_envoy(world, fa, fb, rel, "TRADE_PACT")

            # 3. Alliance formation (empathy/cunning, shared threat, or Half-Elf/Metallic bonus)
            if rel.status == DiplomacyStatus.NEUTRAL and rel.score >= 36.0:
                diplo_bonus = (0.14 if has_dm else 0.0) + (0.08 if has_md else 0.0)
                diplo_penalty = 0.12 if has_iso else 0.0
                ally_chance = clamp(
                    0.08 + 0.22 * avg_emp + 0.16 * avg_cun + (rel.score - 36.0) * 0.008 + diplo_bonus - diplo_penalty,
                    0.04,
                    0.56,
                )
                if rng.random() < ally_chance:
                    if overseas:
                        if cur_year - rel.last_envoy_year >= 15:
                            _send_envoy(world, fa, fb, rel, "ALLIANCE")
                        continue
                    rel.status = DiplomacyStatus.ALLIED
                    rel.score = min(100.0, rel.score + 12.0)
                    _sync_settlement_ally_links(world, fa_id, fb_id, add=True)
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
                    _sync_settlement_ally_links(world, fa_id, fb_id, add=False)
                    reason = "ambitious betrayal" if betrayal else "estrangement and border friction"
                    emit(
                        "ALLIANCE_BROKEN",
                        6,
                        f"The alliance between {fa.name} and {fb.name} collapsed due to {reason}.",
                        [cid for cid in (fa.ruler_id, fb.ruler_id) if cid is not None],
                        fa.capital_settlement_id,
                    )


def _overseas_latency(world: World, ca: set[int], cb: set[int]) -> float:
    """Slower news across the sea: drift scales by 1 / (1 + shortest lane / 30)."""
    wm = world.world_map
    lanes = [wm.lane_between(a, b) for a in ca for b in cb] if wm else []
    d = min((ln.distance for ln in lanes if ln is not None), default=60.0)
    return 1.0 / (1.0 + d / 30.0)


def _send_envoy(world: World, fa: Faction, fb: Faction, rel: DiplomacyRelation, proposal: str) -> None:
    """Dispatch an envoy from fa's capital to fb's capital carrying a proposal (resolved on arrival)."""
    src = world.settlements.get(fa.capital_settlement_id)
    dst = world.settlements.get(fb.capital_settlement_id)
    if src is None or dst is None or not src.alive or not dst.alive:
        return
    if launch_journey(
        world, "ENVOY", src, dst.x, dst.y,
        target_faction_id=fb.id, target_settlement_id=dst.id, payload={"proposal": proposal},
    ) is not None:
        rel.last_envoy_year = world.year


def resolve_envoy_arrival(world: World, j, rng: random.Random, emit: EmitFn) -> None:
    """The receiver re-evaluates the proposal against the *current* relation score."""
    fa, fb = world.factions.get(j.faction_id), world.factions.get(j.target_faction_id or -1)
    if fa is None or fb is None or not fa.alive or not fb.alive:
        return
    rel = get_or_create_relation(world, fa.id, fb.id)
    proposal = str(j.payload.get("proposal", ""))
    actors = [cid for cid in (fa.ruler_id, fb.ruler_id) if cid is not None]
    ok = rel.status in (DiplomacyStatus.NEUTRAL, DiplomacyStatus.ALLIED)
    if proposal == "ALLIANCE" and ok and rel.status == DiplomacyStatus.NEUTRAL and rel.score >= 30.0:
        rel.status = DiplomacyStatus.ALLIED
        rel.score = min(100.0, rel.score + 12.0)
        _sync_settlement_ally_links(world, fa.id, fb.id, add=True)
        emit("ALLIANCE_FORMED", 7, f"{fa.name} and {fb.name} sealed a distant alliance through envoys.", actors, fa.capital_settlement_id)
    elif proposal == "TRADE_PACT" and ok and rel.score >= 15.0 and not rel.embargo:
        rel.trade_pact = True
        emit("TRADE_PACT_SIGNED", 6, f"{fa.name} and {fb.name} signed a trade pact.", actors, fa.capital_settlement_id)
    elif proposal == "EMBASSY" and ok and rel.score >= 5.0:
        rel.has_embassy = True
        rel.score = min(100.0, rel.score + 4.0)
        emit("EMBASSY_ESTABLISHED", 5, f"{fa.name} opened an embassy in {fb.name}.", actors, fa.capital_settlement_id)
    else:
        rel.score = max(-100.0, rel.score - 2.0)
        emit("ENVOY_REJECTED", 4, f"The envoy of {fa.name} was turned away by {fb.name} ({proposal.lower().replace('_', ' ')}).", actors, fa.capital_settlement_id)


def envoy_lost(world: World, j, rng: random.Random, emit: EmitFn) -> None:
    """A lost envoy breeds suspicion on the receiving side."""
    if j.target_faction_id is not None and j.target_faction_id in world.factions and j.faction_id in world.factions:
        rel = get_or_create_relation(world, j.faction_id, j.target_faction_id)
        rel.grudge = round(rel.grudge + 4.0, 2)
        rel.score = max(-100.0, rel.score - 3.0)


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
            severe_trade_crisis = s.trade_unrest >= 35.0
            if not is_rival_house and not severe_trade_crisis and len(towns) < 4:
                continue

            trade_pressure = (s.trade_unrest / 100.0) * 0.45
            ambition_pressure = (
                gov.trait("ambition") * 0.55
                + gov.trait("cunning") * 0.35
                - gov.trait("empathy") * 0.35
                + (0.20 if is_rival_house else 0.0)
                + trade_pressure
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
