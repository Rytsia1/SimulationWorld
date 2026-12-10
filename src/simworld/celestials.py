"""Forgotten Realms Celestial & Divine Intervention System (Ao's Decree, Chosen, Celestial Host, Zealotry & Aasimar)."""

from __future__ import annotations

import math
import random
from typing import Callable

from simworld.artifacts import forge_legendary_artifact
from simworld.diplomacy import get_diplomacy_group, get_or_create_relation
from simworld.abilities import class_bonus
from simworld.knowledge import recompute_settlement_derived_stats
from simworld.pantheon import (
    get_cult_fiend_threat_bonus,
    get_good_divine_power_multiplier,
    get_nature_cleansing_bonus,
    is_celestial_purge_mode,
    purge_apocalyptic_cult,
)
from simworld.models import (
    Biome,
    CelestialHost,
    Character,
    DiplomacyStatus,
    Faction,
    Settlement,
    World,
)
from simworld.races import get_race_spec
from simworld.world_map import BIOME_PROFILES
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]
DeclareWarFn = Callable[[World, Faction, Faction, str, random.Random, EmitFn], object]

TAINTED_GROUPS: frozenset[str] = frozenset({"Tiefling", "Dark_Elf", "Dragonborn_Chromatic"})


def compute_fiend_threat(world: World) -> float:
    """
    Compute global Fiendish Threat Index (0-100) from:
      - Active AbyssalRifts
      - Percentage of habitable map tiles currently CORRUPTED_WASTELAND
      - Living mortal factions bound by an InfernalPact
    """
    active_rifts = sum(1 for r in world.abyssal_rifts.values() if r.active)
    rift_score = min(56.0, active_rifts * 28.0)

    corrupted_score = 0.0
    if world.corrupted_tiles and world.world_map is not None:
        habitable_est = max(1, int(world.world_map.width * world.world_map.height * 0.65))
        corrupted_pct = len(world.corrupted_tiles) / float(habitable_est)
        corrupted_score = min(34.0, corrupted_pct * 850.0)

    pact_factions = sum(1 for f in world.living_factions() if f.has_infernal_pact)
    pact_score = min(36.0, pact_factions * 14.0)

    necropolis_count = sum(1 for s in world.living_settlements() if s.is_necropolis)
    necropolis_score = min(24.0, necropolis_count * 12.0)
    cult_score = get_cult_fiend_threat_bonus(world)

    threat = round(clamp(rift_score + corrupted_score + pact_score + necropolis_score + cult_score, 0.0, 100.0), 2)
    world.fiend_threat = threat
    return threat


def initialize_settlement_faith(world: World, s: Settlement) -> None:
    """Seed initial faith_level (0-100) from race heritage and faction ideology."""
    fac = world.factions.get(s.faction_id)
    ideology = fac.ideology if fac else "Traditionalist"
    base = 42.0
    if ideology in ("Traditionalist", "Flamebound", "Archivist"):
        base += 10.0
    grp = get_diplomacy_group(s.subrace_id)
    if grp in ("Aasimar", "Dragonborn_Metallic", "Elf_HW", "Dwarf", "Halfling"):
        base += 10.0
    elif grp in ("Dark_Elf", "Dragonborn_Chromatic"):
        base -= 14.0
    if s.has_infernal_pact:
        base = 10.0
    s.faith_level = round(clamp(base, 5.0, 95.0), 1)


def update_faith_and_zealotry(world: World) -> None:
    """Yearly update of per-settlement faith_level (0-100) and zealotry decay (0-100)."""
    active_rifts = [r for r in world.abyssal_rifts.values() if r.active]
    for s in world.living_settlements():
        ruler = world.characters.get(s.ruler_id) if s.ruler_id else None
        if s.has_infernal_pact:
            s.faith_level = round(max(0.0, s.faith_level - 4.5), 1)
        else:
            delta = 0.25 + 0.35 * s.archive_level
            if ruler and ruler.alive:
                delta += 1.2 * (ruler.trait("empathy") - 0.45) - 0.6 * max(0.0, ruler.trait("ambition") - 0.65)
                delta += class_bonus(ruler, "faith")
                if ruler.is_chosen:
                    delta += 2.2
            if s.race == "Aasimar":
                delta += 1.5
            if active_rifts and any((s.x - r.x) ** 2 + (s.y - r.y) ** 2 <= 400.0 for r in active_rifts):
                delta += 1.4  # Crisis prayers raise devotion
            s.faith_level = round(clamp(s.faith_level + delta, 0.0, 100.0), 1)

        if s.zealotry > 0.0:
            s.zealotry = round(max(0.0, s.zealotry - 1.2), 1)


def purify_tiles_around(
    world: World,
    cx: float,
    cy: float,
    radius: float,
    emit: EmitFn,
    purifier_label: str,
    actor_ids: list[int] | None = None,
    settlement_id: int | None = None,
) -> int:
    """Restore CORRUPTED_WASTELAND tiles within radius back to their original biomes, halting Corpse Bomb plagues."""
    if world.world_map is None or not world.corrupted_tiles:
        return 0

    r_sq = radius * radius
    to_purify = [
        coord for coord in world.corrupted_tiles.keys()
        if (coord[0] - cx) ** 2 + (coord[1] - cy) ** 2 <= r_sq
    ]
    if not to_purify:
        return 0

    restored_biomes: set[str] = set()
    for coord in to_purify:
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
        restored_biomes.add(orig_biome.value)

    count = len(to_purify)
    impact = 8 if count >= 6 else 7
    biomes_str = "/".join(sorted(restored_biomes)[:3])
    emit(
        "LAND_PURIFIED",
        impact,
        f"LAND PURIFIED: Radiant light from {purifier_label} cleansed {count} corrupted wasteland tiles "
        f"around ({int(round(cx))}, {int(round(cy))}) back into {biomes_str}, halting Abyssal spore plagues!",
        actor_ids or [],
        settlement_id,
    )
    return count


def liberate_infernal_vassal(
    world: World,
    fac: Faction,
    liberator_label: str,
    emit: EmitFn,
    actor_ids: list[int] | None = None,
) -> bool:
    """Shatter a mortal faction's InfernalPact, lifting its soul-tax and beginning diplomatic restoration."""
    if not fac.alive or fac.is_planar or not fac.has_infernal_pact:
        return False

    fac.has_infernal_pact = False
    fac.freed_from_pact = True
    for pact in world.infernal_pacts.values():
        if pact.active and pact.faction_id == fac.id:
            pact.active = False
            pact.broken_year = world.year
    for s in world.faction_settlements(fac.id):
        s.has_infernal_pact = False
        s.freed_from_pact = True
        s.faith_level = round(min(100.0, s.faith_level + 20.0), 1)

    if world.devil_faction_id is not None:
        r_dev = get_or_create_relation(world, fac.id, world.devil_faction_id)
        r_dev.status = DiplomacyStatus.NEUTRAL
        r_dev.score = -65.0

    # Begin restoring diplomatic relations with righteous realms
    for other in world.living_factions():
        if other.id == fac.id:
            continue
        ogrp = get_diplomacy_group(other.subrace_id)
        if ogrp in ("Elf_HW", "Dwarf", "Halfling", "Dragonborn_Metallic", "Aasimar"):
            rel = get_or_create_relation(world, fac.id, other.id)
            rel.score = round(clamp(rel.score + 25.0, -100.0, 100.0), 2)

    emit(
        "PACT_BROKEN",
        8,
        f"INFERNAL PACT SHATTERED: {liberator_label} liberated {fac.name} from the Nine Hells, "
        f"lifting the Soul Tax and restoring hope of mortal reconciliation!",
        actor_ids or ([fac.ruler_id] if fac.ruler_id else []),
        fac.capital_settlement_id,
    )
    return True


def _try_anoint_chosen(world: World, rng: random.Random, emit: EmitFn) -> Character | None:
    """Tier 1 (fiend_threat >= 25): Anoint a virtuous mortal hero (courage & empathy > 0.75) in a devout city."""
    if world.fiend_threat < 25.0:
        return None

    living_settlements = world.living_settlements()
    living_chosen_count = sum(
        1
        for s in living_settlements
        if s.ruler_id is not None
        and (rc := world.characters.get(s.ruler_id)) is not None
        and rc.alive
        and rc.is_chosen
    )
    if living_chosen_count >= 2:
        return None

    active_rifts = [r for r in world.abyssal_rifts.values() if r.active]
    candidates: list[tuple[float, Settlement, Character]] = []

    for s in sorted(living_settlements, key=lambda st: st.id):
        if s.has_infernal_pact or s.faith_level < 60.0 or s.ruler_id is None:
            continue
        ruler = world.characters.get(s.ruler_id)
        if not ruler or not ruler.alive or ruler.is_chosen:
            continue
        courage = ruler.trait("courage")
        empathy = ruler.trait("empathy")
        if courage <= 0.75 or empathy <= 0.75:
            continue
        # Favor threatened settlements near active Rifts or corrupted land
        near_rift = any((s.x - r.x) ** 2 + (s.y - r.y) ** 2 <= 484.0 for r in active_rifts)
        score = s.faith_level * 0.4 + (courage + empathy) * 35.0 + (22.0 if near_rift else 0.0)
        candidates.append((score, s, ruler))

    if not candidates:
        return None
    good_mult = get_good_divine_power_multiplier(world)
    if rng.random() > clamp((0.14 + (world.fiend_threat - 25.0) * 0.005) * good_mult, 0.04, 0.48):
        return None

    candidates.sort(key=lambda item: item[0], reverse=True)
    _, target_s, hero = candidates[0]
    if target_s.is_apocalyptic_cult or target_s.dominant_faith_id == "DARKNESS":
        return None
    hero.is_chosen = True
    hero.chosen_year = world.year
    hero.chosen_generations = max(1, hero.chosen_generations)
    target_s.chosen_bloodline_gens = max(target_s.chosen_bloodline_gens, 1)
    purge_extra = 28.0 if is_celestial_purge_mode(world) else 0.0
    target_s.zealotry = round(min(100.0, target_s.zealotry + 28.0 + purge_extra), 1)
    target_s.faith_level = round(min(100.0, target_s.faith_level + 15.0), 1)
    fac = world.factions.get(target_s.faction_id)
    fac_name = fac.name if fac else target_s.name

    emit(
        "DIVINE_CHOSEN_ANOINTED",
        8,
        f"DIVINE CHOSEN: With Fiendish Threat at {int(world.fiend_threat)}/100, the gods anointed "
        f"{hero.name} of House {hero.house} ({fac_name}, {target_s.name}) as a Mortal Chosen (+50y lifespan, "
        f"pact immunity, anti-fiend radiance)!",
        [hero.id],
        target_s.id,
    )
    if rng.random() < 0.25:
        forge_legendary_artifact(
            world,
            settlement=target_s,
            creator=hero,
            archetype=rng.choice(("Blade", "Aegis")),
            origin_deed="upon being anointed as a Mortal Chosen",
            rng=rng,
            emit=emit,
            is_cursed=False,
        )
    return hero


def _step_chosen_crusades(world: World, rng: random.Random, emit: EmitFn) -> None:
    """Active Mortal Chosen strike nearby AbyssalRifts, purify corrupted land, and liberate Devil vassals."""
    living = world.living_settlements()
    chosen_sites = [
        (s, h)
        for s in living
        if s.ruler_id is not None and (h := world.characters.get(s.ruler_id)) is not None and h.alive and h.is_chosen
    ]
    if not chosen_sites:
        return
    active_rifts = sorted((r for r in world.abyssal_rifts.values() if r.active), key=lambda r: r.id)
    for s, hero in sorted(chosen_sites, key=lambda pair: pair[0].id):

        # Purify nearby CORRUPTED_WASTELAND tiles & Apocalyptic Cults around the Chosen's realm
        if world.corrupted_tiles:
            nat_r = 10.0 * (1.0 + get_nature_cleansing_bonus(world))
            purify_tiles_around(
                world,
                s.x,
                s.y,
                radius=nat_r,
                emit=emit,
                purifier_label=f"Chosen {hero.name} of {s.name}",
                actor_ids=[hero.id],
                settlement_id=s.id,
            )
        for other in living:
            if other.is_apocalyptic_cult and math.hypot(other.x - s.x, other.y - s.y) <= 14.0:
                purge_apocalyptic_cult(
                    world, other, f"Mortal Chosen {hero.name}", s.dominant_faith_id or "LIGHT", emit
                )

        # Strike active Abyssal Rifts within crusade range
        if active_rifts:
            nearest = min(active_rifts, key=lambda r: (r.x - s.x) ** 2 + (r.y - s.y) ** 2)
            if math.hypot(nearest.x - s.x, nearest.y - s.y) <= 24.0 and nearest.active:
                magic_dead = (world.year <= world.spellplague_until and world.spellplague_until > 0) or any(
                    dmz.active and ((s.x - dmz.x) ** 2 + (s.y - dmz.y) ** 2 <= dmz.radius * dmz.radius)
                    for dmz in world.dead_magic_zones.values()
                )
                good_mult = get_good_divine_power_multiplier(world)
                smite = rng.uniform(75.0, 125.0) * good_mult * (0.5 if magic_dead else 1.0)
                nearest.strength -= smite
                purify_tiles_around(
                    world,
                    nearest.x,
                    nearest.y,
                    radius=4.0,
                    emit=emit,
                    purifier_label=f"Chosen {hero.name}",
                    actor_ids=[hero.id],
                    settlement_id=s.id,
                )
                if nearest.strength <= 0.0:
                    nearest.strength = 0.0
                    nearest.active = False
                    nearest.closed_year = world.year
                    nearest.closed_by = f"Chosen {hero.name}"
                    s.zealotry = round(min(100.0, s.zealotry + 25.0), 1)
                    emit(
                        "ABYSSAL_RIFT_CLOSED",
                        10,
                        f"ABYSSAL RIFT SEALED BY CHOSEN: Mortal Chosen {hero.name} of House {hero.house} "
                        f"shattered the Demon Rift at ({nearest.x}, {nearest.y})!",
                        [hero.id],
                        s.id,
                    )

        # Liberate adjacent Devil vassal factions
        if rng.random() < 0.22:
            vassal_towns = [
                vt for vt in world.living_settlements()
                if vt.has_infernal_pact and math.hypot(vt.x - s.x, vt.y - s.y) <= 18.0
            ]
            if vassal_towns:
                vt = rng.choice(vassal_towns)
                vfac = world.factions.get(vt.faction_id)
                if vfac and vfac.has_infernal_pact:
                    liberate_infernal_vassal(
                        world, vfac, f"Mortal Chosen {hero.name} of House {hero.house}", emit, [hero.id]
                    )
                    s.zealotry = round(min(100.0, s.zealotry + 20.0), 1)


def _try_spawn_celestial_host(world: World, rng: random.Random, emit: EmitFn) -> CelestialHost | None:
    """Tier 2 (fiend_threat >= 60, outside 200-year cooldown): Descend a temporary Celestial Host."""
    if world.fiend_threat < 60.0 or world.year < world.celestial_cooldown_until:
        return None
    if any(h.active for h in world.celestial_hosts.values()):
        return None

    active_rifts = sorted((r for r in world.abyssal_rifts.values() if r.active), key=lambda r: r.id)
    vassal_towns = [s for s in world.living_settlements() if s.has_infernal_pact]
    if active_rifts:
        target = max(active_rifts, key=lambda r: r.strength)
        tx, ty = float(target.x), float(target.y)
        target_label = f"Abyssal Rift ({target.x}, {target.y})"
    elif vassal_towns:
        target_s = max(vassal_towns, key=lambda s: s.population)
        tx, ty = target_s.x, target_s.y
        target_label = f"Infernal stronghold {target_s.name}"
    else:
        return None

    from simworld.planar import pick_archangel

    hid = world.allocate_host_id()
    good_mult = get_good_divine_power_multiplier(world)
    purge_mode = is_celestial_purge_mode(world)
    archangel = pick_archangel(world, rng, prefer_aspect=("PURGE" if purge_mode else None))
    aspect = archangel.faction_aspect if archangel is not None else ("PURGE" if purge_mode else "MERCY")
    duration = max(4, int(round(rng.randint(8, 13) * clamp(good_mult, 0.50, 1.35))))
    host = CelestialHost(
        id=hid,
        x=tx,
        y=ty,
        descended_year=world.year,
        expires_year=world.year + duration,
        strength=round(rng.uniform(650.0, 920.0) * good_mult, 1),
        active=True,
        lord_id=archangel.id if archangel else None,
        lord_name=archangel.name if archangel else None,
        aspect=aspect,
    )
    if archangel is not None:
        archangel.rifts_or_descents_led += 1
        archangel.history.append(f"Y{world.year}: Led Celestial Host ({aspect}) to {target_label}")
        if len(archangel.history) > 6:
            del archangel.history[:-6]
    world.celestial_hosts[hid] = host

    impact = 10 if world.fiend_threat >= 75.0 else 9
    mode_tag = f" [{aspect} CHOIR — WRATHFUL CRUSADE]" if aspect == "PURGE" else " [MERCY CHOIR]"
    leader_str = f"led by Archangel {archangel.name} ({archangel.epithet}), " if archangel else ""
    emit(
        "CELESTIAL_HOST_DESCENDED",
        impact,
        f"CELESTIAL HOST DESCENDED{mode_tag}: With Fiendish Threat reaching {int(world.fiend_threat)}/100 "
        f"(Divine Power {int(good_mult * 100)}%), {leader_str}Solars, Planetars, and Devas descended upon {target_label} "
        f"to purge fiendish corruption!",
        [],
        None,
    )
    return host


def _step_celestial_hosts(world: World, rng: random.Random, emit: EmitFn) -> None:
    """Advance active Tier-2 Celestial Host campaigns, then enforce a strict 200-year cosmic cooldown upon ascent."""
    active_hosts = sorted((h for h in world.celestial_hosts.values() if h.active), key=lambda h: h.id)
    for host in active_hosts:
        active_rifts = sorted((r for r in world.abyssal_rifts.values() if r.active), key=lambda r: r.id)
        vassal_towns = [s for s in world.living_settlements() if s.has_infernal_pact]

        did_battle = False
        good_mult = get_good_divine_power_multiplier(world)
        purge_mode = is_celestial_purge_mode(world)
        if active_rifts:
            target = min(active_rifts, key=lambda r: (r.x - host.x) ** 2 + (r.y - host.y) ** 2)
            host.x, host.y = float(target.x), float(target.y)
            aspect_smite = 1.20 if host.aspect == "PURGE" else 0.95
            smite = rng.uniform(155.0, 235.0) * good_mult * aspect_smite
            target.strength -= smite
            target.casualties += int(smite * 1.5)
            did_battle = True

            # Purify corrupted land around the Rift battleground (Mercy Choir cleanses wider!)
            purify_rad = (6.5 if host.aspect == "MERCY" else 4.5) * (1.0 + get_nature_cleansing_bonus(world))
            purified = purify_tiles_around(
                world,
                host.x,
                host.y,
                radius=purify_rad,
                emit=emit,
                purifier_label=(f"Archangel {host.lord_name}'s Celestial Host" if host.lord_name else "the Celestial Host"),
            )
            host.tiles_purified += purified

            # Mark nearby mortal cities as saved by the Celestial Host (triggers Aasimar & Zealotry!)
            for s in world.living_settlements():
                if math.hypot(s.x - host.x, s.y - host.y) <= 18.0:
                    if s.is_apocalyptic_cult:
                        purge_apocalyptic_cult(world, s, "the Celestial Host", "LIGHT", emit)
                    if not s.has_infernal_pact:
                        s.celestial_saved_year = world.year
                        s.faith_level = round(min(100.0, s.faith_level + 18.0), 1)
                        if s.id not in host.saved_settlement_ids:
                            host.saved_settlement_ids.add(s.id)
                            z_add = 72.0 if (purge_mode or host.aspect == "PURGE") else 32.0
                            s.zealotry = round(min(100.0, s.zealotry + z_add), 1)

            if target.strength <= 0.0:
                target.strength = 0.0
                target.active = False
                target.closed_year = world.year
                target.closed_by = f"Archangel {host.lord_name}" if host.lord_name else "Celestial Host"
                host.rifts_closed += 1
                cmd_label = f"Archangel {host.lord_name}'s Celestial Host" if host.lord_name else "The Celestial Host"
                emit(
                    "ABYSSAL_RIFT_CLOSED",
                    10,
                    f"ABYSSAL RIFT SEALED BY CELESTIALS: {cmd_label} banished the Abyssal Horde and "
                    f"sealed Rift ({target.x}, {target.y}) in radiant fire!",
                    [],
                    None,
                )
                living = world.living_settlements()
                if living and rng.random() < 0.35:
                    from simworld.planar import forge_planar_artifact

                    near = min(living, key=lambda s: (s.x - target.x) ** 2 + (s.y - target.y) ** 2)
                    lord_obj = world.planar_lords.get(host.lord_id) if host.lord_id else None
                    forge_planar_artifact(
                        world, near, "CELESTIAL_REALMS", lord_obj,
                        f"bequeathed after sealing Abyssal Rift #{target.id}", rng, emit,
                    )

        elif vassal_towns:
            vt = min(vassal_towns, key=lambda s: (s.x - host.x) ** 2 + (s.y - host.y) ** 2)
            host.x, host.y = vt.x, vt.y
            vfac = world.factions.get(vt.faction_id)
            if vfac and liberate_infernal_vassal(world, vfac, "The Celestial Host", emit):
                host.vassals_liberated += 1
                vt.celestial_saved_year = world.year
                vt.zealotry = round(min(100.0, vt.zealotry + 35.0), 1)
                host.saved_settlement_ids.add(vt.id)
                did_battle = True

        # Cleanse any remaining corrupted tiles within reach
        if world.corrupted_tiles:
            sample_coord = min(world.corrupted_tiles.keys(), key=lambda c: (c[0] - host.x) ** 2 + (c[1] - host.y) ** 2)
            purified = purify_tiles_around(
                world, sample_coord[0], sample_coord[1], radius=6.0, emit=emit, purifier_label="the Celestial Host"
            )
            host.tiles_purified += purified

        # Ascend once campaign expires or all Rifts & Infernal vassals are purged
        remaining_rifts = any(r.active for r in world.abyssal_rifts.values())
        remaining_vassals = any(f.has_infernal_pact for f in world.living_factions())
        if world.year >= host.expires_year or (not remaining_rifts and not remaining_vassals and not did_battle):
            host.active = False
            cooldown = int(round(clamp(200.0 / min(1.0, max(0.45, good_mult)), 200.0, 360.0)))
            world.celestial_cooldown_until = world.year + cooldown
            emit(
                "CELESTIAL_HOST_ASCENDED",
                7,
                f"CELESTIAL ASCENT: Having sealed {host.rifts_closed} Rift(s), liberated {host.vassals_liberated} "
                f"Infernal vassal(s), and purified {host.tiles_purified} wasteland tiles, the Celestial Host "
                f"returned to the Upper Planes ({cooldown}-year cosmic non-interference cooldown).",
                [],
                None,
            )


def _step_zealotry_holy_wars(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    declare_war_fn: DeclareWarFn,
) -> None:
    """High mortal zealotry after Divine Intervention can ignite Holy Wars against 'tainted' neighbors."""
    living_towns = world.living_settlements()
    purge_mode = is_celestial_purge_mode(world)
    zeal_floor = 30.0 if purge_mode else 45.0
    if not any(s.zealotry >= zeal_floor for s in living_towns):
        return

    active_wars = [w for w in world.wars.values() if w.active]
    if len(active_wars) >= 4:
        return

    busy_fids: set[int] = set()
    for w in active_wars:
        busy_fids.add(w.attacker_faction_id)
        busy_fids.add(w.defender_faction_id)

    living_factions = sorted(world.living_factions(), key=lambda f: f.id)
    if len(living_factions) < 2:
        return

    towns_by_fid: dict[int, list[Settlement]] = {}
    for s in living_towns:
        towns_by_fid.setdefault(s.faction_id, []).append(s)

    for fac in living_factions:
        if fac.id in busy_fids or fac.has_infernal_pact:
            continue
        ftowns = towns_by_fid.get(fac.id, [])
        if not ftowns:
            continue
        max_zeal = max(s.zealotry for s in ftowns)
        if max_zeal < zeal_floor:
            continue
        base_hw_prob = clamp((max_zeal - (zeal_floor - 5.0)) * 0.0045 * (1.8 if purge_mode else 1.0), 0.02, 0.30)
        if rng.random() > base_hw_prob:
            continue

        # Find a neighbor perceived as "tainted" (Tiefling, Dark Elf, Chromatic Dragonborn, or current/former Devil vassal)
        cx = sum(s.x for s in ftowns) / len(ftowns)
        cy = sum(s.y for s in ftowns) / len(ftowns)
        tainted_targets: list[tuple[float, Faction, str]] = []
        for other in living_factions:
            if other.id == fac.id or other.id in busy_fids:
                continue
            rel = get_or_create_relation(world, fac.id, other.id)
            if rel.status in (DiplomacyStatus.AT_WAR, DiplomacyStatus.TRUCE, DiplomacyStatus.ALLIED):
                continue
            ogrp = get_diplomacy_group(other.subrace_id)
            taint_reason = ""
            if other.has_infernal_pact:
                taint_reason = "Infernal vassalage"
            elif ogrp == "Tiefling" and not other.stigma_cleared:
                taint_reason = "fiendish heritage"
            elif ogrp in TAINTED_GROUPS:
                taint_reason = f"{ogrp.replace('_', ' ')} shadow lineage"
            elif other.freed_from_pact:
                taint_reason = "past Infernal taint"
            elif any(st.is_apocalyptic_cult for st in towns_by_fid.get(other.id, [])):
                taint_reason = "Apocalyptic Cult heresy"
            if not taint_reason:
                continue
            otowns = towns_by_fid.get(other.id, [])
            if not otowns:
                continue
            ox = sum(s.x for s in otowns) / len(otowns)
            oy = sum(s.y for s in otowns) / len(otowns)
            dist = math.hypot(cx - ox, cy - oy)
            if dist <= 34.0:
                tainted_targets.append((dist, other, taint_reason))

        if not tainted_targets:
            continue

        tainted_targets.sort(key=lambda item: item[0])
        _, target_fac, taint_reason = tainted_targets[0]

        # Consume part of zealotry upon mobilizing the crusade
        for s in ftowns:
            s.zealotry = round(max(0.0, s.zealotry - 30.0), 1)

        emit(
            "HOLY_WAR_DECLARED",
            8,
            f"HOLY WAR: Swept by post-intervention zealotry, {fac.name} proclaimed a Holy Crusade against "
            f"{target_fac.name} over perceived {taint_reason}!",
            [cid for cid in (fac.ruler_id, target_fac.ruler_id) if cid is not None],
            fac.capital_settlement_id,
        )
        declare_war_fn(world, fac, target_fac, "holy_crusade", rng, emit)
        busy_fids.add(fac.id)
        busy_fids.add(target_fac.id)
        break


def _step_aasimar_emergence(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    spawn_char_fn: Callable[[World, str, str, int, int | None, int, str, random.Random], Character],
    create_faction_fn: Callable[[World, Settlement, Character, random.Random], Faction],
    max_active_settlements: int,
) -> None:
    """
    Emergent Race: Aasimar (absent at Year 0).
    Emerges in settlements housing a CHOSEN bloodline for 3+ generations OR directly saved by a Celestial Host.
    """
    living = world.living_settlements()
    for s in living:
        if s.race == "Aasimar" or s.minority_race is not None or s.has_infernal_pact:
            continue
        chosen_lineage = s.chosen_bloodline_gens >= 3
        celestial_blessed = s.celestial_saved_year is not None
        if (chosen_lineage or celestial_blessed) and rng.random() < 0.45:
            s.minority_race = "aasimar"
            first_ever = "aasimar" not in world.emerged_races
            world.emerged_races.add("aasimar")
            reason = (
                "three generations of a Mortal Chosen's sacred bloodline"
                if chosen_lineage
                else "salvation by a descending Celestial Host"
            )
            emit(
                "EMERGENT_RACE_BORN",
                8,
                f"EMERGENT PEOPLE: Touched by {reason}, an Aasimar bloodline awakened in {s.name}"
                + (" — the first Aasimar in the world!" if first_ever else "."),
                [s.ruler_id] if s.ruler_id else [],
                s.id,
            )

    # Aasimar minority can found an independent Aasimar sanctuary/faction
    if len(living) >= max_active_settlements or world.world_map is None:
        return

    aasimar_hosts = [s for s in living if s.minority_race == "aasimar" and s.population >= 130]
    if not aasimar_hosts or rng.random() > 0.42:
        return

    host = rng.choice(aasimar_hosts)
    occupied = [(st.x, st.y) for st in living]
    tile = world.world_map.find_best_expansion_tile(
        origin_x=host.x,
        origin_y=host.y,
        subrace_id="aasimar",
        occupied_coords=occupied,
        rng=rng,
        min_dist=5.5,
        prefer_safe=True,
    )
    if tile is None:
        return

    from simworld.worldgen import create_region_for_tile

    used = {r.name for r in world.regions.values()}
    dest = create_region_for_tile(world, tile, rng, used)
    spec = get_race_spec("aasimar")
    settlers = max(60, min(135, int(host.population * 0.25)))
    host.population = max(40, host.population - settlers)
    food_share = min(host.food * 0.25, settlers * 2.2)
    host.food = max(0.0, host.food - food_share)

    new_sid = world.allocate_settlement_id()
    founder = spawn_char_fn(world, "", "aasimar", rng.randint(24, 42), None, new_sid, "FOUNDER", rng)
    inherited = {t for t in sorted(host.known_techs) if rng.random() < 0.78}
    colony = Settlement(
        id=new_sid,
        name=dest.name,
        population=settlers,
        food=max(140.0, food_share),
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
        faith_level=78.0,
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
        f"AASIMAR SANCTUARY: Radiant Aasimar pilgrims from {host.name} founded {colony.name} ({tile.biome.value}), "
        f"led by {founder.name} of House {founder.house}.",
        [founder.id],
        colony.id,
    )


def update_divine_balance(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    declare_war_fn: DeclareWarFn,
    spawn_char_fn: Callable[[World, str, str, int, int | None, int, str, random.Random], Character],
    create_faction_fn: Callable[[World, Settlement, Character, random.Random], Faction],
    max_active_settlements: int = 20,
) -> None:
    """
    Yearly Divine Balance pipeline obeying Ao's Decree (Cosmic Non-Interference):
      1. Compute global Fiendish Threat Index (0-100).
      2. Update per-settlement faith_level & zealotry decay.
      3. Tier 1 (fiend_threat >= 25): Anoint Mortal Chosen & execute Chosen anti-fiend crusades.
      4. Tier 2 (fiend_threat >= 60, outside 200y cooldown): Descend Celestial Host & purify land.
      5. Unintended consequence: Mortal Zealotry can ignite Holy Wars against tainted neighbors.
      6. Decadal check: Emergent Race Aasimar.
    """
    compute_fiend_threat(world)
    update_faith_and_zealotry(world)

    # Tier 1: Mortal Chosen
    _try_anoint_chosen(world, rng, emit)
    _step_chosen_crusades(world, rng, emit)

    # Tier 2: Celestial Host
    _try_spawn_celestial_host(world, rng, emit)
    _step_celestial_hosts(world, rng, emit)

    # Unintended Consequence: Mortal Zealotry -> Holy Wars
    _step_zealotry_holy_wars(world, rng, emit, declare_war_fn)

    # Decadal Emergent Race Check: Aasimar
    if world.year % 10 == 0:
        _step_aasimar_emergence(
            world,
            rng,
            emit,
            spawn_char_fn=spawn_char_fn,
            create_faction_fn=create_faction_fn,
            max_active_settlements=max_active_settlements,
        )
