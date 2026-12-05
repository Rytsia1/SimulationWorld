"""Living Dungeons (Ruin Layers): Permanent Ruin Nodes, Multi-Layer Archaeology & Awakening Ancient Threats."""

from __future__ import annotations

import math
import random
from typing import Callable

from simworld.artifacts import try_rediscover_buried_artifact
from simworld.knowledge import TECH_CATALOG, recompute_settlement_derived_stats
from simworld.models import (
    AbyssalRift,
    DeadMagicZone,
    LivingDungeon,
    Settlement,
    World,
)
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]

LAYER_NAMES: dict[int, str] = {
    1: "Outer Ruins",
    2: "Inner Vaults",
    3: "Deep Sanctum",
}


def _infer_sealed_threat(world: World, s: Settlement, cause: str) -> tuple[str | None, str | None]:
    """Derive an authentic ancient seal/threat from the fallen city's history and cause of destruction."""
    lower = cause.lower()
    fac = world.factions.get(s.faction_id)
    ruler = world.characters.get(s.ruler_id) if s.ruler_id else None

    if s.is_necropolis or s.undead_ratio >= 0.35 or (ruler is not None and ruler.is_lich):
        return ("DORMANT_LICH", f"Sealed Phylactery Crypt of {s.name}")
    if (
        s.has_infernal_pact
        or (fac is not None and fac.has_infernal_pact)
        or "abyssal" in lower
        or "rift" in lower
        or "demon" in lower
        or "corpse bomb" in lower
    ):
        return ("ABYSSAL_SEAL", f"Cracked Abyssal Seal beneath {s.name}")
    if "spellplague" in lower or "weave" in lower or s.magic_dependency >= 0.55:
        return ("ARCANE_ANOMALY", f"Unstable Mythallar Core of {s.name}")
    if "dragon" in lower or "wyrm" in lower:
        return ("WYRM_LAIR", f"Slumbering Wyrm Hoard of {s.name}")
    return (None, None)


def _infer_ruin_type(s: Settlement) -> str:
    """Classify a fallen settlement into one of the 5 Phase 10.3 ruin archetypes."""
    if s.biome.value == "UNDERGROUND":
        return "UNDERGROUND_COMPLEX"
    if s.has_academy or s.arcane_level >= 3.5:
        return "LOST_LABORATORY"
    if s.archive_level >= 2:
        return "ANCIENT_LIBRARY"
    if "temple" in s.buildings and s.faith_devotion >= 0.75:
        return "BURIED_TEMPLE"
    return "ABANDONED_CITY"


def create_living_dungeon_from_ruin(
    world: World,
    s: Settlement,
    cause: str,
    emit: EmitFn,
) -> LivingDungeon:
    """Transform a destroyed settlement into a persistent Living Dungeon node on the map."""
    threat_code, threat_label = _infer_sealed_threat(world, s, cause)
    ruin_type = _infer_ruin_type(s)
    did = world.allocate_dungeon_id()
    base_tier = 2 if threat_code is not None else 1
    if len(s.known_techs) >= 5 or s.has_archive:
        base_tier = min(3, base_tier + 1)

    dungeon = LivingDungeon(
        id=did,
        name=f"Ruins of {s.name}",
        origin_settlement_id=s.id,
        origin_settlement_name=s.name,
        origin_race=s.race,
        biome=s.biome,
        region_id=s.region_id,
        x=round(s.x, 1),
        y=round(s.y, 1),
        created_year=world.year,
        fall_cause=cause,
        buried_techs=set(s.known_techs),
        relic_cache=max(2, min(10, 2 + s.relics + s.archive_level * 2)),
        sealed_threat=threat_code,
        sealed_threat_label=threat_label,
        sealed_threat_awakened=False,
        danger_tier=base_tier,
        layers_explored=0,
        max_layers=3,
        status="INTACT",
        ruin_type=ruin_type,
        provenance_summary=(
            f"{ruin_type} formed in Year {world.year} when {s.name} ({s.race}) fell to {cause}."
        ),
    )
    world.dungeons[did] = dungeon

    seal_note = f" — sealing a {threat_label}" if threat_label else ""
    tech_note = f"{len(dungeon.buried_techs)} buried techs" if dungeon.buried_techs else "ancient vaults"
    emit(
        "DUNGEON_FORMED",
        7 if threat_code else 5,
        f"LIVING DUNGEON FORMED: {dungeon.name} ({s.race}, fallen to {cause}) became a permanent Tier-{base_tier} "
        f"ruin preserving {tech_note}{seal_note}.",
        [],
        s.id,
    )
    return dungeon


def _awaken_sealed_threat(
    world: World,
    dungeon: LivingDungeon,
    delver_settlement: Settlement,
    delver_label: str,
    rng: random.Random,
    emit: EmitFn,
    actor_ids: list[int] | None = None,
) -> str:
    """Unleash the ancient sealed threat buried in Layer 3 of a Living Dungeon!"""
    dungeon.sealed_threat_awakened = True
    threat = dungeon.sealed_threat
    age = max(1, world.year - dungeon.created_year)

    if threat == "ABYSSAL_SEAL":
        rid = world.allocate_rift_id()
        rift = AbyssalRift(
            id=rid,
            x=int(round(dungeon.x)),
            y=int(round(dungeon.y)),
            opened_year=world.year,
            strength=round(rng.uniform(420.0, 680.0), 1),
            max_strength=680.0,
            active=True,
        )
        world.abyssal_rifts[rid] = rift
        summary = (
            f"ANCIENT SEAL BROKEN: After {age:,} years, {delver_label} breached the Deep Sanctum of "
            f"{dungeon.name} and shattered an Abyssal Seal — tearing open Abyssal Rift #{rid}!"
        )
        note = f"Y{world.year}: Shattered Abyssal Seal -> opened Abyssal Rift #{rid}"
    elif threat == "DORMANT_LICH":
        lost_pop = max(25, int(delver_settlement.population * rng.uniform(0.14, 0.28)))
        delver_settlement.population = max(25, delver_settlement.population - lost_pop)
        delver_settlement.undead_ratio = round(min(0.85, delver_settlement.undead_ratio + 0.24), 4)
        summary = (
            f"ANCIENT LICH AWAKENED: Delving the Deep Sanctum of {dungeon.name} after {age:,} years, "
            f"{delver_label} roused a dormant Lich! Necromantic blight swept {delver_settlement.name} "
            f"(-{lost_pop:,} lives, Undead {int(delver_settlement.undead_ratio * 100)}%)!"
        )
        note = f"Y{world.year}: Awakened Dormant Lich -> blighted {delver_settlement.name}"
    elif threat == "ARCANE_ANOMALY":
        did = world.allocate_dmz_id()
        dmz = DeadMagicZone(
            id=did,
            x=dungeon.x,
            y=dungeon.y,
            radius=round(rng.uniform(8.5, 13.0), 1),
            created_year=world.year,
            expires_year=world.year + rng.randint(55, 110),
            origin_name=dungeon.name,
            active=True,
        )
        world.dead_magic_zones[did] = dmz
        world.weave_stability = round(max(12.0, world.weave_stability - 14.0), 1)
        summary = (
            f"ARCANE ANOMALY RUPTURED: Excavators ({delver_label}) pierced the unstable Mythallar vault of "
            f"{dungeon.name} after {age:,} years, blasting a Dead Magic Zone and draining The Weave to "
            f"{int(world.weave_stability)}/100!"
        )
        note = f"Y{world.year}: Ruptured Arcane Anomaly -> Dead Magic Zone #{did}"
    else:  # WYRM_LAIR
        world.dragon_population = min(140, world.dragon_population + rng.randint(6, 12))
        lost_pop = max(20, int(delver_settlement.population * rng.uniform(0.12, 0.24)))
        delver_settlement.population = max(25, delver_settlement.population - lost_pop)
        delver_settlement.fortification = round(max(0.0, delver_settlement.fortification - 0.25), 3)
        recompute_settlement_derived_stats(delver_settlement)
        summary = (
            f"ELDER WYRM ROUSED: {delver_label} disturbed the {age:,}-year slumber of an Elder Wyrm in "
            f"{dungeon.name}, scorching {delver_settlement.name} (-{lost_pop:,} lives)!"
        )
        note = f"Y{world.year}: Roused Elder Wyrm -> scorched {delver_settlement.name}"

    dungeon.discoveries.append(note)
    emit(
        "DUNGEON_THREAT_AWAKENED",
        10 if threat == "ABYSSAL_SEAL" else 9,
        summary,
        actor_ids or ([delver_settlement.ruler_id] if delver_settlement.ruler_id else []),
        delver_settlement.id,
    )
    return note


def delve_living_dungeon(
    world: World,
    dungeon: LivingDungeon,
    delver_settlement: Settlement,
    delver_label: str,
    delver_race: str,
    rng: random.Random,
    emit: EmitFn,
    actor_ids: list[int] | None = None,
    skill_bonus: float = 0.0,
) -> dict[str, object]:
    """
    Excavate the next layer (1 -> 2 -> 3) of a Living Dungeon.
    Returns summary dict of discoveries (techs, artifacts, relics, awakened threat).
    """
    if dungeon.status == "DEPLETED" or not delver_settlement.alive:
        return {"delved": False}

    layer = min(dungeon.max_layers, dungeon.layers_explored + 1)
    dungeon.layers_explored = layer
    dungeon.delves_count += 1
    dungeon.last_delve_year = world.year
    dungeon.status = "DEPLETED" if layer >= dungeon.max_layers else "PARTIAL"
    age = max(1, world.year - dungeon.created_year)
    layer_name = LAYER_NAMES.get(layer, f"Layer {layer}")

    outcome: dict[str, object] = {
        "delved": True,
        "layer": layer,
        "ruin_type": dungeon.ruin_type,
        "tech_recovered": None,
        "artifact_recovered": None,
        "threat_awakened": False,
    }

    # 1. Recover relics + Phase 10.3 RuinType thematic bonus
    relic_gain = max(1, min(dungeon.relic_cache, layer + 1))
    if dungeon.ruin_type == "UNDERGROUND_COMPLEX":
        relic_gain += 1
    dungeon.relic_cache = max(0, dungeon.relic_cache - relic_gain)
    delver_settlement.relics += relic_gain
    if dungeon.ruin_type in ("LOST_LABORATORY", "ANCIENT_LIBRARY"):
        delver_settlement.arcane_level = round(min(10.0, delver_settlement.arcane_level + 0.25), 2)
    elif dungeon.ruin_type == "BURIED_TEMPLE" and not delver_settlement.is_apocalyptic_cult:
        delver_settlement.faith_devotion = round(min(0.98, delver_settlement.faith_devotion + 0.04), 3)

    # 2. Recover buried / lost technology (prefer civilization-wide lost_techs on Layers 2-3!)
    eligible_techs = [
        t for t in sorted(dungeon.buried_techs)
        if t in TECH_CATALOG and t not in delver_settlement.known_techs
    ]
    recovered_tid: str | None = None
    if eligible_techs:
        lost_candidates = [t for t in eligible_techs if t in world.lost_techs]
        if lost_candidates and (layer >= 2 or rng.random() < 0.45):
            recovered_tid = lost_candidates[0]
        else:
            # Layer 1 favors lower-tier techs; deeper layers unlock higher tiers
            eligible_techs.sort(key=lambda t: (TECH_CATALOG[t].tier, t), reverse=(layer >= 2))
            recovered_tid = eligible_techs[0]

    if recovered_tid is not None:
        dungeon.buried_techs.discard(recovered_tid)
        delver_settlement.known_techs.add(recovered_tid)
        recompute_settlement_derived_stats(delver_settlement)
        tlabel = TECH_CATALOG[recovered_tid].label
        was_global_lost = recovered_tid in world.lost_techs
        if was_global_lost:
            world.lost_techs.discard(recovered_tid)
            reg = world.regions.get(dungeon.region_id)
            if reg is not None:
                reg.buried_techs.discard(recovered_tid)
        outcome["tech_recovered"] = recovered_tid
        dungeon.discoveries.append(
            f"Y{world.year}: {delver_label} ({delver_race}) recovered {tlabel} from {layer_name}"
        )
        if was_global_lost:
            emit(
                "TECH_REDISCOVERED",
                10,
                f"ARCHAEOLOGICAL BREAKTHROUGH: Excavating the {layer_name} of {dungeon.name} "
                f"({age:,}y old {dungeon.origin_race} ruin), {delver_label} ({delver_race}) rediscovered "
                f"the lost art of {tlabel} for {delver_settlement.name}!",
                actor_ids or ([delver_settlement.ruler_id] if delver_settlement.ruler_id else []),
                delver_settlement.id,
            )

    # 3. Attempt to unearth a buried Legendary Artifact on Layers 2-3!
    if layer >= 2:
        art = try_rediscover_buried_artifact(
            world,
            finder_settlement=delver_settlement,
            finder_label=f"{delver_label} delving {dungeon.name}",
            finder_race=delver_race,
            rng=rng,
            emit=emit,
            region_id=dungeon.region_id,
            actor_ids=actor_ids,
            min_burial_years=100,
            prob=0.55 if layer == 3 else 0.30,
        )
        if art is not None:
            outcome["artifact_recovered"] = art.name
            dungeon.discoveries.append(f"Y{world.year}: Unearthed Legendary Artifact '{art.name}' in {layer_name}")

    # 3b. Primordial Ruin -> Language Decipherment progress or Ancient Curse Backfire!
    if dungeon.is_primordial and dungeon.ancient_civ_id and dungeon.ancient_civ_id in world.ancient_civilizations:
        from simworld.ancients import advance_language_decipherment, trigger_premature_translation_backfire

        civ = world.ancient_civilizations[dungeon.ancient_civ_id]
        if not civ.language_deciphered and layer >= 3 and rng.random() < 0.30:
            trigger_premature_translation_backfire(world, civ, delver_settlement, delver_label, rng, emit)
            dungeon.discoveries.append(
                f"Y{world.year}: Misreading {civ.language_name} triggered an Ancient Curse Backfire!"
            )
        else:
            gain = 24.0 + 8.0 * layer
            deciphered_now = advance_language_decipherment(
                world, civ, delver_settlement, delver_label, gain, rng, emit
            )
            if deciphered_now:
                dungeon.discoveries.append(
                    f"Y{world.year}: Deciphered {civ.language_name} & unlocked '{civ.secret_name}'"
                )

    recompute_settlement_derived_stats(delver_settlement)

    # Emit expedition chronicle
    find_parts: list[str] = []
    if outcome["tech_recovered"]:
        find_parts.append(f"recovered {TECH_CATALOG[str(outcome['tech_recovered'])].label}")
    if outcome["artifact_recovered"]:
        find_parts.append(f"unearthed '{outcome['artifact_recovered']}'")
    if not find_parts:
        find_parts.append(f"cataloged +{relic_gain} ancient relics")
    emit(
        "DUNGEON_DELVED",
        7 if (layer >= 2 or outcome["tech_recovered"] or outcome["artifact_recovered"]) else 5,
        f"RUIN EXCAVATION ({layer}/{dungeon.max_layers}): After {age:,} years, {delver_label} ({delver_race}) "
        f"delved the {layer_name} of {dungeon.name} ({dungeon.origin_race}) and {', '.join(find_parts)}.",
        actor_ids or ([delver_settlement.ruler_id] if delver_settlement.ruler_id else []),
        delver_settlement.id,
    )

    # 4. Deep Sanctum (Layer 3) Seal Breach check -> Awakening ancient threats!
    if layer >= dungeon.max_layers and dungeon.sealed_threat and not dungeon.sealed_threat_awakened:
        breach_prob = clamp(0.54 - 0.16 * skill_bonus, 0.28, 0.68)
        if rng.random() < breach_prob:
            _awaken_sealed_threat(world, dungeon, delver_settlement, delver_label, rng, emit, actor_ids=actor_ids)
            outcome["threat_awakened"] = True

    return outcome


def step_dungeons_decadal(world: World, rng: random.Random, emit: EmitFn) -> None:
    """
    Every 10 years:
    - Age ancient dungeons (escalating danger_tier as monsters & dark magic infest old ruins).
    - Curious civilizations (especially a different race centuries/millennia later) launch archaeological delves.
    """
    if world.year % 10 != 0 or not world.dungeons:
        return

    open_dungeons: list[LivingDungeon] = []
    for d in world.dungeons.values():
        age = world.year - d.created_year
        if age >= 2500:
            d.danger_tier = max(d.danger_tier, 4)
        elif age >= 1000:
            d.danger_tier = max(d.danger_tier, 3)
        elif age >= 350:
            d.danger_tier = max(d.danger_tier, 2)
        if d.status != "DEPLETED" and (world.year - d.last_delve_year) >= 120 and age >= 150:
            open_dungeons.append(d)

    if not open_dungeons or rng.random() > 0.14:
        return

    living = world.living_settlements()
    if not living:
        return

    # Prefer older dungeons for epic multi-century/millennium archaeological rediscoveries
    open_dungeons.sort(key=lambda d: (d.created_year, d.id))
    dungeon = rng.choice(open_dungeons[: min(4, len(open_dungeons))])

    # Prefer a curious settlement of a different race within expedition reach
    scored: list[tuple[float, Settlement]] = []
    for s in living:
        ruler = world.characters.get(s.ruler_id) if s.ruler_id else None
        cur = ruler.trait("curiosity") if (ruler and ruler.alive) else 0.5
        dist = math.hypot(s.x - dungeon.x, s.y - dungeon.y)
        cross_bonus = 18.0 if s.race != dungeon.origin_race else 0.0
        score = cur * 30.0 + cross_bonus + max(0.0, 40.0 - dist) * 0.5 + (6.0 if s.has_archive else 0.0)
        scored.append((score, s))
    scored.sort(key=lambda item: item[0], reverse=True)
    delver = scored[0][1]
    ruler = world.characters.get(delver.ruler_id) if delver.ruler_id else None
    label = f"archaeologists of {delver.name}" if not ruler else f"{ruler.name}'s archaeological expedition from {delver.name}"
    skill = (ruler.trait("curiosity") + ruler.trait("cunning")) * 0.5 if ruler else 0.5

    delve_living_dungeon(
        world,
        dungeon=dungeon,
        delver_settlement=delver,
        delver_label=label,
        delver_race=delver.race,
        rng=rng,
        emit=emit,
        actor_ids=[ruler.id] if ruler else [],
        skill_bonus=skill,
    )


def serialize_living_dungeons(world: World) -> list[dict[str, object]]:
    """Serialize all permanent Living Dungeon nodes for the 60x60 web atlas."""
    if not world.dungeons:
        return []
    return [
        {
            "id": d.id,
            "name": d.name,
            "originRace": d.origin_race,
            "biome": d.biome.value,
            "x": d.x,
            "y": d.y,
            "createdYear": d.created_year,
            "fallCause": d.fall_cause,
            "layersExplored": d.layers_explored,
            "maxLayers": d.max_layers,
            "status": d.status,
            "dangerTier": d.danger_tier,
            "buriedTechsCount": len(d.buried_techs),
            "sealedThreat": d.sealed_threat if not d.sealed_threat_awakened else None,
            "sealedThreatAwakened": d.sealed_threat_awakened,
            "isPrimordial": d.is_primordial,
            "ancientCivName": (
                world.ancient_civilizations[d.ancient_civ_id].name
                if (d.ancient_civ_id and d.ancient_civ_id in world.ancient_civilizations)
                else None
            ),
        }
        for d in sorted(world.dungeons.values(), key=lambda x: x.id)
    ]
