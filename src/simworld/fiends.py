"""Forgotten Realms-inspired Fiendish Factions: Demons (Abyssal Rift), Devils (Infernal Pact), Blood War & Tiefling."""

from __future__ import annotations

import math
import random
from typing import Callable

from simworld.diplomacy import (
    compute_initial_relation_score,
    get_diplomacy_group,
    get_or_create_relation,
)
from simworld.knowledge import burn_archive_and_check_loss, recompute_settlement_derived_stats
from simworld.magic import has_active_mythal
from simworld.models import (
    AbyssalRift,
    Biome,
    Character,
    DiplomacyStatus,
    Faction,
    FactionTier,
    InfernalPact,
    Region,
    Settlement,
    World,
)
from simworld.pantheon import (
    get_faith_pact_acceptance_multiplier,
    get_settlement_domain_modifier,
    handle_mass_casualty_faith_shock,
    try_trickery_pact_loophole,
)
from simworld.races import get_race_spec
from simworld.world_map import BIOME_PROFILES
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]
KillCharFn = Callable[[Character, str], None]
DestroySettlementFn = Callable[[Settlement, str, int], None]


def ensure_fiendish_factions(world: World) -> tuple[Faction, Faction]:
    """Ensure the two off-map Planar Fiend factions (Devil & Demon) exist and maintain Blood War rivalry."""
    if world.devil_faction_id is None or world.devil_faction_id not in world.factions:
        fid_dev = world.allocate_faction_id()
        devil = Faction(
            id=fid_dev,
            name="Infernal Dominion (Nine Hells)",
            ruling_house="Asmodean",
            capital_settlement_id=0,
            ruler_id=None,
            ideology="Lawful Evil",
            founded_year=1,
            race="Devil",
            subrace_id="devil",
            tier=FactionTier.EMPIRE,
            is_planar=True,
            alive=True,
        )
        world.factions[fid_dev] = devil
        world.devil_faction_id = fid_dev

    if world.demon_faction_id is None or world.demon_faction_id not in world.factions:
        fid_dem = world.allocate_faction_id()
        demon = Faction(
            id=fid_dem,
            name="Abyssal Horde",
            ruling_house="Abyssal",
            capital_settlement_id=0,
            ruler_id=None,
            ideology="Chaotic Evil",
            founded_year=1,
            race="Demon",
            subrace_id="demon",
            tier=FactionTier.EMPIRE,
            is_planar=True,
            alive=True,
        )
        world.factions[fid_dem] = demon
        world.demon_faction_id = fid_dem

    # Hardcode eternal Blood War (-100, AT_WAR) between Demon and Devil
    rel_bw = get_or_create_relation(world, world.devil_faction_id, world.demon_faction_id)
    rel_bw.score = -100.0
    rel_bw.status = DiplomacyStatus.AT_WAR
    rel_bw.grudge = 100.0

    return world.factions[world.devil_faction_id], world.factions[world.demon_faction_id]


def enforce_fiendish_diplomacy_locks(world: World) -> None:
    """
    Enforce 12x12 Fiendish Diplomacy Locks:
      - Demon (HARD_LOCKED): permanently -100 AT_WAR to all mortals & Devils (immune to decay/mediation).
      - Devil (NEGOTIABLE_EVIL): exact 12x12 matrix baseline; +50 VASSAL under Infernal Pact;
        temporary +40 bonus while fighting Demons during an active Abyssal Rift.
    """
    if world.demon_faction_id is None or world.devil_faction_id is None:
        return
    devil_fac, _demon_fac = ensure_fiendish_factions(world)
    has_active_rift = any(r.active for r in world.abyssal_rifts.values())

    for fac in world.living_factions():
        # Demon is permanently -100 AT_WAR with every mortal faction (immune to decay & mediation)
        r_dem = get_or_create_relation(world, world.demon_faction_id, fac.id)
        r_dem.score = -100.0
        r_dem.status = DiplomacyStatus.AT_WAR
        r_dem.grudge = 100.0

        # Devil (NEGOTIABLE_EVIL): matrix baseline, VASSAL (+50) under Pact, or temporary +40 Blood War bonus
        r_dev = get_or_create_relation(world, world.devil_faction_id, fac.id)
        base_score = compute_initial_relation_score(world, devil_fac, fac)

        if fac.has_infernal_pact:
            r_dev.score = 50.0
            r_dev.status = DiplomacyStatus.VASSAL
            r_dev.blood_war_bonus_applied = False
            continue

        if r_dev.status == DiplomacyStatus.VASSAL:
            r_dev.status = DiplomacyStatus.NEUTRAL

        if has_active_rift and world.year <= r_dev.blood_war_bonus_until:
            if not r_dev.blood_war_bonus_applied:
                r_dev.score = round(clamp(r_dev.score + 40.0, -100.0, 100.0), 2)
                r_dev.blood_war_bonus_applied = True
            if world.year <= world.blood_war_truce_until or r_dev.score >= -15.0:
                r_dev.status = DiplomacyStatus.TRUCE
        else:
            if r_dev.blood_war_bonus_applied:
                r_dev.score = round(clamp(r_dev.score - 40.0, -100.0, 100.0), 2)
                r_dev.blood_war_bonus_applied = False
            if world.year <= world.blood_war_truce_until:
                r_dev.status = DiplomacyStatus.TRUCE
            else:
                if r_dev.status in (DiplomacyStatus.TRUCE, DiplomacyStatus.ALLIED):
                    r_dev.status = DiplomacyStatus.NEUTRAL
                r_dev.score = min(base_score, -65.0) if fac.freed_from_pact else base_score


def grant_blood_war_devil_bonus(
    world: World,
    faction_id: int,
    emit: EmitFn,
    duration: int = 5,
) -> bool:
    """Grant temporary +40 Devil relation bonus to a mortal faction actively fighting Demons."""
    if world.devil_faction_id is None:
        return False
    fac = world.factions.get(faction_id)
    if not fac or not fac.alive or fac.is_planar or fac.has_infernal_pact:
        return False

    r_dev = get_or_create_relation(world, world.devil_faction_id, fac.id)
    newly_applied = False
    if not r_dev.blood_war_bonus_applied:
        r_dev.score = round(clamp(r_dev.score + 40.0, -100.0, 100.0), 2)
        r_dev.blood_war_bonus_applied = True
        newly_applied = True
    r_dev.blood_war_bonus_until = max(r_dev.blood_war_bonus_until, world.year + duration)

    if r_dev.score >= -15.0 and r_dev.status == DiplomacyStatus.NEUTRAL:
        r_dev.status = DiplomacyStatus.TRUCE
        if world.year > world.blood_war_truce_until:
            world.blood_war_truce_until = world.year + 25
            emit(
                "BLOOD_WAR_TRUCE",
                9,
                f"BLOOD WAR TRUCE: Fighting the Abyssal Horde side by side warmed Infernal relations with "
                f"{fac.name} (+40), forging a 25-year Blood War Truce against the Demon Rifts!",
                [fac.ruler_id] if fac.ruler_id else [],
                fac.capital_settlement_id,
            )
    return newly_applied


def clear_tiefling_stigma(
    world: World,
    fac: Faction,
    reason: str,
    emit: EmitFn,
) -> bool:
    """
    Per-Faction Tiefling Stigma Decay: when a Tiefling faction fights Demons/Devils or breaks
    an Infernal Pact, permanently clear its initial stigma (+25 to all mortal races).
    """
    if not fac.alive or fac.is_planar or fac.race != "Tiefling" or fac.stigma_cleared:
        return False

    fac.stigma_cleared = True
    for other in sorted(world.living_factions(), key=lambda f: f.id):
        if other.id == fac.id or other.race == "Tiefling":
            continue
        rel = get_or_create_relation(world, fac.id, other.id)
        rel.score = round(clamp(rel.score + 25.0, -100.0, 100.0), 2)

    emit(
        "TIEFLING_STIGMA_CLEARED",
        8,
        f"STIGMA CLEARED: By {reason}, the Tieflings of {fac.name} proved their defiance of the lower planes, "
        f"permanently earning +25 standing with all mortal realms!",
        [fac.ruler_id] if fac.ruler_id else [],
        fac.capital_settlement_id,
    )
    return True


def compute_infernal_pact_acceptance_prob(
    world: World,
    fac: Faction,
    is_desperate: bool,
) -> float:
    """
    Scale Infernal Pact acceptance probability directly from the faction's relation score with Devil.
    Dark Elves (-20) and Chromatic Dragonborn (-15) sit closest to zero and are statistically most vulnerable.
    """
    devil_id = world.devil_faction_id
    if devil_id is None:
        return 0.0
    r_dev = get_or_create_relation(world, devil_id, fac.id)
    rel_factor = clamp((r_dev.score + 90.0) / 80.0, 0.08, 1.0)
    base_prob = 0.36 if is_desperate else 0.18
    faith_mult = get_faith_pact_acceptance_multiplier(world, fac)
    return round(clamp(base_prob * rel_factor * faith_mult, 0.01, 0.72), 4)


def sign_infernal_pact(
    world: World,
    fac: Faction,
    ruler: Character | None,
    reason: str,
    emit: EmitFn,
) -> InfernalPact:
    """Execute an Infernal Pact: +50 VASSAL with Devil, and -60 standing with good mortal races."""
    devil_id = world.devil_faction_id
    if devil_id is None:
        devil_fac, _ = ensure_fiendish_factions(world)
        devil_id = devil_fac.id

    from simworld.planar import pick_archdevil

    archdevil = pick_archdevil(world, random.Random((world.seed ^ (world.year * 2654435761) ^ fac.id) & 0xFFFFFFFF))
    pid = world.allocate_pact_id()
    pact = InfernalPact(
        id=pid,
        faction_id=fac.id,
        devil_faction_id=devil_id,
        signed_year=world.year,
        dark_tech_bonus=0.65,
        military_boost_until=world.year + 15,
        soul_tax_active=True,
        active=True,
        lord_id=archdevil.id if archdevil else None,
        lord_name=f"{archdevil.name} ({archdevil.faction_aspect})" if archdevil else None,
    )
    if archdevil is not None:
        archdevil.contracts_brokered += 1
        archdevil.history.append(f"Y{world.year}: Bound {fac.name} in Faction Infernal Pact")
        if len(archdevil.history) > 6:
            del archdevil.history[:-6]
    world.infernal_pacts[pid] = pact
    fac.has_infernal_pact = True
    fac.pact_years = 0

    # Immediate dark tech & military boost on all faction settlements
    for s in world.faction_settlements(fac.id):
        s.has_infernal_pact = True
        s.pact_years = 0
        s.relics += 4
        recompute_settlement_derived_stats(s)

    # Immediate Devil Vassalage (+50, VASSAL)
    r_dev = get_or_create_relation(world, devil_id, fac.id)
    r_dev.score = 50.0
    r_dev.status = DiplomacyStatus.VASSAL
    r_dev.blood_war_bonus_applied = False

    # Diplomatic Fallout: -60 standing immediately with Elf_HW, Dwarf, Halfling, and Dragonborn_Metallic
    for other in world.living_factions():
        if other.id == fac.id:
            continue
        ogrp = get_diplomacy_group(other.subrace_id)
        if ogrp in ("Elf_HW", "Dwarf", "Halfling", "Dragonborn_Metallic"):
            rel = get_or_create_relation(world, fac.id, other.id)
            rel.score = round(clamp(rel.score - 60.0, -100.0, 100.0), 2)
            rel.grudge += 25.0
            if rel.status == DiplomacyStatus.ALLIED:
                rel.status = DiplomacyStatus.NEUTRAL

    ruler_label = f"{ruler.name} of House {ruler.house}" if ruler else f"House {fac.ruling_house}"
    devil_label = f"Archdevil {pact.lord_name}" if pact.lord_name else "the Infernal Dominion"
    emit(
        "INFERNAL_PACT_SIGNED",
        9,
        f"INFERNAL PACT: Driven by {reason}, {ruler_label} ({fac.name}) signed a soul-contract with {devil_label} "
        f"(VASSAL +50), gaining dark power while alienating righteous realms (-60)!",
        [ruler.id] if ruler else [],
        fac.capital_settlement_id,
    )
    return pact


def _corrupt_tile(world: World, x: int, y: int, heal_year: int) -> None:
    if world.world_map is None:
        return
    if not (0 <= x < world.world_map.width and 0 <= y < world.world_map.height):
        return
    tile = world.world_map.tile_at(x, y)
    if tile.biome in (Biome.OCEAN, Biome.CORRUPTED_WASTELAND):
        return
    orig_biome = tile.biome
    world.corrupted_tiles[(x, y)] = (orig_biome, heal_year)
    prof = BIOME_PROFILES[Biome.CORRUPTED_WASTELAND]
    tile.biome = Biome.CORRUPTED_WASTELAND
    tile.base_food_yield = prof.base_food_yield
    tile.base_defense = prof.base_defense
    tile.mineral_richness = prof.mineral_richness
    tile.disaster_risk = prof.disaster_risk
    tile.carrying_capacity = prof.carrying_capacity
    tile.is_danger_zone = True


def _heal_corrupted_tiles(world: World) -> None:
    if world.world_map is None or not world.corrupted_tiles:
        return
    active_rifts = [r for r in world.abyssal_rifts.values() if r.active]
    to_heal: list[tuple[int, int]] = []
    for (tx, ty), (orig_biome, heal_year) in world.corrupted_tiles.items():
        if world.year < heal_year:
            continue
        # Do not heal while an active Rift still sits nearby
        if any(math.hypot(tx - r.x, ty - r.y) <= r.radius + 1 for r in active_rifts):
            continue
        to_heal.append((tx, ty))

    for coord in to_heal:
        orig_biome, _ = world.corrupted_tiles.pop(coord)
        tile = world.world_map.tile_at(coord[0], coord[1])
        prof = BIOME_PROFILES[orig_biome]
        tile.biome = orig_biome
        tile.base_food_yield = prof.base_food_yield
        tile.base_defense = prof.base_defense
        tile.mineral_richness = prof.mineral_richness
        tile.disaster_risk = prof.disaster_risk
        tile.carrying_capacity = prof.carrying_capacity
        tile.is_danger_zone = (orig_biome == Biome.VOLCANIC) or (
            orig_biome not in (Biome.OCEAN, Biome.UNDERGROUND) and coord[0] >= world.danger_corridor_x
        )


def _open_abyssal_rift(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    trigger_reason: str,
) -> AbyssalRift | None:
    if world.world_map is None:
        return None
    habitable = [
        t for t in world.world_map.tiles
        if t.biome not in (Biome.OCEAN, Biome.CORRUPTED_WASTELAND)
    ]
    if not habitable:
        return None

    # Prefer tiles within 10..22 tiles of a living settlement so the invasion meaningfully threatens history
    living = world.living_settlements()
    near_candidates = [
        t for t in habitable
        if any(4.0 <= math.hypot(t.x - s.x, t.y - s.y) <= 16.0 for s in living)
    ] if living else habitable
    pool = near_candidates if near_candidates else habitable
    tile = rng.choice(pool)

    from simworld.planar import forge_planar_artifact, pick_demon_lord

    demon_lord = pick_demon_lord(world, rng)
    rid = world.allocate_rift_id()
    strength = round(rng.uniform(480.0, 760.0), 1)
    rift = AbyssalRift(
        id=rid,
        x=tile.x,
        y=tile.y,
        opened_year=world.year,
        strength=strength,
        max_strength=strength,
        radius=3,
        active=True,
        lord_id=demon_lord.id if demon_lord else None,
        lord_name=demon_lord.name if demon_lord else None,
    )
    if demon_lord is not None:
        demon_lord.rifts_or_descents_led += 1
        demon_lord.history.append(f"Y{world.year}: Opened Abyssal Rift #{rid} at ({tile.x}, {tile.y})")
        if len(demon_lord.history) > 6:
            del demon_lord.history[:-6]
    world.abyssal_rifts[rid] = rift

    # Immediately scar tiles around the Rift into CORRUPTED_WASTELAND
    for dy in range(-2, 3):
        for dx in range(-2, 3):
            if dx * dx + dy * dy <= 5:
                _corrupt_tile(world, tile.x + dx, tile.y + dy, world.year + 55)

    lord_clause = (
        f" led by Demon Lord {demon_lord.name} ({demon_lord.epithet})"
        if demon_lord is not None
        else ""
    )
    emit(
        "ABYSSAL_RIFT_OPENED",
        10,
        f"ABYSSAL RIFT OPENED: {trigger_reason} tore open a demonic portal{lord_clause} at ({tile.x}, {tile.y}), "
        f"corrupting the land into a wasteland!",
        [],
        None,
    )
    if living and rng.random() < 0.25:
        nearest_city = min(living, key=lambda s: (s.x - tile.x) ** 2 + (s.y - tile.y) ** 2)
        forge_planar_artifact(
            world, nearest_city, "THE_ABYSS", demon_lord,
            f"hurled from Abyssal Rift #{rid} during {demon_lord.name if demon_lord else 'demonic'} invasion",
            rng, emit,
        )
    return rift


def _offer_infernal_pacts(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    fiend_intensity: float = 1.0,
) -> None:
    devil_id = world.devil_faction_id
    if devil_id is None:
        return

    # Identify mortal factions currently losing a war
    desperate_factions: set[int] = set()
    for w in world.wars.values():
        if not w.active:
            continue
        atk_pop = sum(s.population for s in world.faction_settlements(w.attacker_faction_id))
        def_pop = sum(s.population for s in world.faction_settlements(w.defender_faction_id))
        if atk_pop < def_pop * 0.78:
            desperate_factions.add(w.attacker_faction_id)
        if def_pop < atk_pop * 0.78:
            desperate_factions.add(w.defender_faction_id)

    for fac in sorted(world.living_factions(), key=lambda f: f.id):
        if fac.has_infernal_pact or fac.race in ("Tiefling", "Aasimar"):
            continue
        if get_race_spec(fac.subrace_id).has_trait("pact_immune"):
            continue
        ruler = world.characters.get(fac.ruler_id) if fac.ruler_id else None
        if not ruler or not ruler.alive or ruler.is_chosen:
            continue

        r_dev = get_or_create_relation(world, devil_id, fac.id)
        is_desperate = fac.id in desperate_factions
        amb_thresh = 0.72 if r_dev.score >= -25.0 else 0.80
        is_corrupt_ambition = ruler.trait("ambition") > amb_thresh and ruler.trait("empathy") < 0.32
        if not (is_desperate or is_corrupt_ambition):
            continue

        # Righteous races resist unless truly desperate
        grp = get_diplomacy_group(fac.subrace_id)
        if grp in ("Elf_HW", "Dwarf", "Halfling", "Dragonborn_Metallic", "Aasimar") and not is_desperate:
            continue

        sign_prob = clamp(
            compute_infernal_pact_acceptance_prob(world, fac, is_desperate) * fiend_intensity,
            0.02,
            0.65,
        )
        if rng.random() > sign_prob:
            continue

        reason = "desperation in war" if is_desperate else "unbridled ambition"
        sign_infernal_pact(world, fac, ruler, reason, emit)


def _check_pact_rebellions(world: World, rng: random.Random, emit: EmitFn) -> None:
    """Allow virtuous or rebellious successor rulers to break free from an Infernal Pact (PACT_BROKEN)."""
    for fac in sorted(world.living_factions(), key=lambda f: f.id):
        if not fac.has_infernal_pact:
            continue
        fac.pact_years += 1
        for s in world.faction_settlements(fac.id):
            s.has_infernal_pact = True
            s.pact_years += 1

        if fac.pact_years < 35:
            continue
        if try_trickery_pact_loophole(world, fac, rng, emit):
            continue
        ruler = world.characters.get(fac.ruler_id) if fac.ruler_id else None
        if not ruler or not ruler.alive:
            continue

        rebel_drive = ruler.trait("courage") * 0.5 + ruler.trait("empathy") * 0.5 - 0.55
        if rebel_drive > 0.0 and rng.random() < (rebel_drive * 0.045):
            fac.has_infernal_pact = False
            fac.freed_from_pact = True
            for pact in world.infernal_pacts.values():
                if pact.active and pact.faction_id == fac.id:
                    pact.active = False
                    pact.broken_year = world.year
            for s in world.faction_settlements(fac.id):
                s.has_infernal_pact = False
                s.freed_from_pact = True
            if world.devil_faction_id is not None:
                r_dev = get_or_create_relation(world, fac.id, world.devil_faction_id)
                r_dev.status = DiplomacyStatus.NEUTRAL
                r_dev.score = -65.0
            emit(
                "PACT_BROKEN",
                8,
                f"PACT BROKEN: {ruler.name} of House {ruler.house} ({fac.name}) defied the Nine Hells "
                f"and shattered their Infernal Pact after {fac.pact_years} years of servitude!",
                [ruler.id],
                fac.capital_settlement_id,
            )
            if fac.race == "Tiefling":
                clear_tiefling_stigma(world, fac, "shattering an Infernal Pact", emit)


def step_fiends_year(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
    destroy_settlement_fn: DestroySettlementFn,
    spawn_char_fn: Callable[[World, str, str, int, int | None, int, str, random.Random], Character],
    create_faction_fn: Callable[[World, Settlement, Character, random.Random], Faction],
    max_active_settlements: int = 20,
    fiend_intensity: float = 1.0,
) -> None:
    """Yearly tick for Abyssal Rifts, Demon Wastelands, Infernal Pacts, The Blood War, and Tieflings."""
    ensure_fiendish_factions(world)
    enforce_fiendish_diplomacy_locks(world)

    # 1. Heal expired CORRUPTED_WASTELAND tiles once Rifts are closed
    _heal_corrupted_tiles(world)

    # 2. Check Abyssal Rift trigger (periodic chance or massive mortal war casualties)
    active_rifts = sorted((r for r in world.abyssal_rifts.values() if r.active), key=lambda r: r.id)
    max_rifts = min(4, max(2, int(round(2.0 * fiend_intensity))))
    rift_start_year = 40 if fiend_intensity > 1.5 else 75
    last_rift_year = max((r.opened_year for r in world.abyssal_rifts.values()), default=-9999)
    rift_cooldown = int(round(90.0 / max(0.5, fiend_intensity)))
    if len(active_rifts) < max_rifts and world.year >= rift_start_year and (world.year - last_rift_year) >= rift_cooldown:
        bloody_war = any(w.active and w.casualties >= 480 for w in world.wars.values())
        cult_bonus = sum(1 for s in world.living_settlements() if s.is_apocalyptic_cult) * 0.015
        open_prob = clamp(((0.045 if bloody_war else 0.008) + cult_bonus) * fiend_intensity, 0.005, 0.30)
        if rng.random() < open_prob:
            reason = (
                "Apocalyptic Cult summoning rites"
                if cult_bonus > 0.0 and not bloody_war
                else ("Massive bloodshed in mortal wars" if bloody_war else "A thinning of the planar veil")
            )
            new_rift = _open_abyssal_rift(world, rng, emit, reason)
            if new_rift:
                if fiend_intensity > 1.0:
                    scale = 1.0 + 0.35 * (fiend_intensity - 1.0)
                    new_rift.strength = round(new_rift.strength * scale, 1)
                    new_rift.max_strength = new_rift.strength
                active_rifts.append(new_rift)

    # 3. Devil Infernal Pact offers & Mortal Pact Rebellions
    _offer_infernal_pacts(world, rng, emit, fiend_intensity=fiend_intensity)
    _check_pact_rebellions(world, rng, emit)

    # 4. Resolve active Abyssal Rifts & The Blood War (Demon vs Devil + Mortal Coalition)
    total_ever = max(1, len(world.settlements))
    razed_count = sum(1 for s in world.settlements.values() if not s.alive)
    crisis_critical = (razed_count / total_ever >= 0.15) or (len(active_rifts) >= 2)

    if active_rifts and crisis_critical and world.year > world.blood_war_truce_until:
        world.blood_war_truce_until = world.year + 25
        emit(
            "BLOOD_WAR_TRUCE",
            9,
            "ENEMY OF MY ENEMY: As the Abyssal tide threatened the continent, the Infernal Dominion "
            "offered a 25-year Blood War Truce to mortal realms to crush the Demon Rifts together!",
            [],
            None,
        )

    truce_active = world.year <= world.blood_war_truce_until

    # Tiefling Stigma Decay: fighting an Infernal-Pact Devil vassal in war redeems the Tiefling faction
    for w in world.wars.values():
        if not w.active:
            continue
        atk_side = {w.attacker_faction_id} | w.attacker_allies
        def_side = {w.defender_faction_id} | w.defender_allies
        atk_has_vassal = any(
            (f := world.factions.get(fid)) is not None and f.alive and f.has_infernal_pact for fid in atk_side
        )
        def_has_vassal = any(
            (f := world.factions.get(fid)) is not None and f.alive and f.has_infernal_pact for fid in def_side
        )
        if def_has_vassal:
            for fid in sorted(atk_side):
                fac = world.factions.get(fid)
                if fac and fac.race == "Tiefling" and not fac.stigma_cleared:
                    clear_tiefling_stigma(world, fac, "waging war against an Infernal vassal", emit)
        if atk_has_vassal:
            for fid in sorted(def_side):
                fac = world.factions.get(fid)
                if fac and fac.race == "Tiefling" and not fac.stigma_cleared:
                    clear_tiefling_stigma(world, fac, "defying an Infernal vassal in war", emit)

    for rift in active_rifts:
        if not rift.active:
            continue
        # (a) Demon forces corrupt nearby tiles & raid nearby mortal settlements
        if rng.random() < 0.45:
            ox = rift.x + rng.randint(-rift.radius, rift.radius)
            oy = rift.y + rng.randint(-rift.radius, rift.radius)
            _corrupt_tile(world, ox, oy, world.year + 55)

        living = world.living_settlements()
        nearby_towns = [
            s for s in living if math.hypot(s.x - rift.x, s.y - rift.y) <= 13.0
        ]
        # Chaotic Evil Demon Infighting (-50 rivalry): if no mortals are nearby, rival Demon Rifts clash!
        if not nearby_towns:
            other_rifts = [r for r in active_rifts if r.active and r.id != rift.id]
            if other_rifts:
                rival_rift = min(other_rifts, key=lambda r: math.hypot(r.x - rift.x, r.y - rift.y))
                clash_dmg = round(rng.uniform(32.0, 58.0), 1)
                rift.strength -= clash_dmg
                rival_rift.strength -= clash_dmg * 0.85
                rift.casualties += int(clash_dmg * 1.2)
                rival_rift.casualties += int(clash_dmg)
                if rng.random() < 0.35:
                    emit(
                        "DEMON_INFIGHTING",
                        7,
                        f"ABYSSAL INFIGHTING: With no mortal prey near Rift ({rift.x}, {rift.y}), Chaotic Evil "
                        f"Demon warbands turned on rival hordes from Rift ({rival_rift.x}, {rival_rift.y})!",
                        [],
                        None,
                    )

        for s in nearby_towns:
            if rng.random() > 0.30:
                continue
            death_res = get_settlement_domain_modifier(world, s, "demon_rift_resistance")
            mythal_mult = 0.45 if has_active_mythal(world, s) else 1.0
            loss_frac = rng.uniform(0.08, 0.22) * max(0.55, 1.0 - death_res) * mythal_mult
            loss = max(12, int(s.population * loss_frac))
            s.population = max(0, s.population - loss)
            rift.casualties += loss
            if s.population >= 25:
                burn_archive_and_check_loss(
                    world,
                    s,
                    cause="a Demon raid from the Abyssal Rift",
                    rng=rng,
                    emit=emit,
                    severity=0.45,
                )
                if loss_frac >= 0.18 and s.population < 220:
                    handle_mass_casualty_faith_shock(
                        world, s, 0.42, "an Abyssal Rift demon assault", rng, emit
                    )
            else:
                destroy_settlement_fn(s, "the Abyssal Horde", 9)

        # (b) The Blood War: Devil Legions automatically prioritize attacking active Abyssal Rifts!
        devil_legion_power = rng.uniform(55.0, 95.0) * (1.25 if truce_active else 1.0)
        rift.strength -= devil_legion_power
        rift.casualties += int(devil_legion_power * 1.4)

        if rng.random() < 0.28:
            emit(
                "BLOOD_WAR_CLASH",
                8,
                f"BLOOD WAR: Infernal Legions clashed fiercely with the Abyssal Horde at Rift ({rift.x}, {rift.y}), "
                f"driving its planar strength down to {max(0, int(rift.strength))}.",
                [],
                None,
            )
            if rift.casualties >= 400:
                from simworld.landmarks import apply_extreme_terrain_mutation

                apply_extreme_terrain_mutation(
                    world,
                    "HELLFIRE_CHASM",
                    float(rift.x),
                    float(rift.y),
                    f"Infernal Legions and Abyssal hordes tore open a brimstone rift during the Blood War ({rift.casualties:,} casualties).",
                    rng,
                    emit,
                    casualties=rift.casualties,
                )

        # (c) Mortal Expeditionary/Crusade pressure against the Rift (grants +40 Blood War Devil bonus & clears Tiefling stigma!)
        crusade_power = 0.0
        crusading_fids: set[int] = set()
        crusaders = [
            s for s in world.living_settlements()
            if s.population >= 150 and math.hypot(s.x - rift.x, s.y - rift.y) <= (28.0 if truce_active else 18.0)
        ]
        for cs in crusaders[:4]:
            crusade_power += cs.population * 0.03 * (1.0 + 0.1 * cs.tech_level) * (1.35 if truce_active else 1.0)
            cs.population = max(40, cs.population - max(6, int(cs.population * 0.025)))
            crusading_fids.add(cs.faction_id)
        rift.strength -= crusade_power

        for fid in sorted(crusading_fids):
            grant_blood_war_devil_bonus(world, fid, emit, duration=5)
            cfac = world.factions.get(fid)
            if cfac and cfac.race == "Tiefling" and not cfac.stigma_cleared:
                clear_tiefling_stigma(world, cfac, f"marching against the Abyssal Rift at ({rift.x}, {rift.y})", emit)

        # (d) Check if Rift is closed!
        if rift.strength <= 0.0:
            rift.strength = 0.0
            rift.active = False
            rift.closed_year = world.year
            if truce_active:
                rift.closed_by = "Mortal-Infernal Blood War Coalition"
            elif crusade_power > devil_legion_power:
                rift.closed_by = "Mortal Armies"
            else:
                rift.closed_by = "Infernal Legions"

            emit(
                "ABYSSAL_RIFT_CLOSED",
                10,
                f"ABYSSAL RIFT CLOSED: After {max(1, world.year - rift.opened_year)} years, the Rift at "
                f"({rift.x}, {rift.y}) was sealed by {rift.closed_by} ({rift.casualties:,} casualties).",
                [],
                None,
            )

    # 5. Decadal Check (every 10 years): Emergent Race Tiefling
    if world.year % 10 == 0:
        _step_tiefling_emergence(
            world,
            rng,
            emit,
            spawn_char_fn=spawn_char_fn,
            create_faction_fn=create_faction_fn,
            max_active_settlements=max_active_settlements,
        )


def _step_tiefling_emergence(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    spawn_char_fn: Callable[[World, str, str, int, int | None, int, str, random.Random], Character],
    create_faction_fn: Callable[[World, Settlement, Character, random.Random], Faction],
    max_active_settlements: int,
) -> None:
    """
    Tiefling emerges if a mortal settlement maintains an Infernal Pact for >= 100 years,
    OR frees itself from Devil rule after >= 40 years under a pact.
    """
    living = world.living_settlements()
    for s in living:
        if s.race == "Tiefling" or s.minority_race is not None:
            continue
        long_pact = s.has_infernal_pact and s.pact_years >= 100
        freed_legacy = s.freed_from_pact and s.pact_years >= 40
        if (long_pact or freed_legacy) and rng.random() < 0.45:
            s.minority_race = "tiefling"
            first_ever = "tiefling" not in world.emerged_races
            world.emerged_races.add("tiefling")
            reason = (
                "a century under an Infernal Pact"
                if long_pact
                else "generations of Infernal bondage before breaking free"
            )
            emit(
                "EMERGENT_RACE_BORN",
                8,
                f"EMERGENT PEOPLE: Shaped by {reason}, a Tiefling bloodline emerged in {s.name}"
                + (" — the first Tieflings in the world!" if first_ever else "."),
                [s.ruler_id] if s.ruler_id else [],
                s.id,
            )

    # Tiefling minority can found an independent Tiefling settlement/faction
    if len(living) >= max_active_settlements or world.world_map is None:
        return

    tiefling_hosts = [s for s in living if s.minority_race == "tiefling" and s.population >= 130]
    if not tiefling_hosts or rng.random() > 0.42:
        return

    host = rng.choice(tiefling_hosts)
    occupied = [(st.x, st.y) for st in living]
    tile = world.world_map.find_best_expansion_tile(
        origin_x=host.x,
        origin_y=host.y,
        subrace_id="tiefling",
        occupied_coords=occupied,
        rng=rng,
        min_dist=5.5,
        prefer_safe=False,
    )
    if tile is None:
        return

    from simworld.worldgen import create_region_for_tile

    used = {r.name for r in world.regions.values()}
    dest = create_region_for_tile(world, tile, rng, used)
    spec = get_race_spec("tiefling")
    settlers = max(60, min(135, int(host.population * 0.25)))
    host.population = max(40, host.population - settlers)
    food_share = min(host.food * 0.25, settlers * 2.2)
    host.food = max(0.0, host.food - food_share)

    new_sid = world.allocate_settlement_id()
    founder = spawn_char_fn(world, "", "tiefling", rng.randint(22, 34), None, new_sid, "FOUNDER", rng)
    inherited = {t for t in sorted(host.known_techs) if rng.random() < 0.75}
    colony = Settlement(
        id=new_sid,
        name=dest.name,
        population=settlers,
        food=max(130.0, food_share),
        x=float(tile.x),
        y=float(tile.y),
        tech_level=1.0,
        ruler_id=founder.id,
        is_danger_zone=tile.is_danger_zone,
        biome=tile.biome,
        region_id=dest.id,
        founded_year=world.year,
        race=spec.race,
        subrace_id=spec.id,
        fortification=0.14,
        known_techs=inherited,
    )
    recompute_settlement_derived_stats(colony)
    fac = create_faction_fn(world, colony, founder, rng)
    get_or_create_relation(world, host.faction_id, fac.id)

    world.settlements[colony.id] = colony
    dest.settled_by = colony.id
    host.minority_race = None

    emit(
        "HYBRID_SETTLEMENT_FOUNDED",
        8,
        f"TIEFLING FOUNDING: Tiefling exiles from {host.name} established {colony.name} ({tile.biome.value}), "
        f"led by {founder.name} of House {founder.house}.",
        [founder.id],
        colony.id,
    )
