"""Lichdom & Undying Rulers: Ascension Rituals, Phylactery Regeneration, Necropolis Transformation & Hero Hunts."""

from __future__ import annotations

import math
import random
from typing import Callable

from simworld.artifacts import forge_legendary_artifact
from simworld.diplomacy import get_diplomacy_group, get_or_create_relation
from simworld.models import Character, DiplomacyStatus, Faction, Settlement, World
from simworld.races import get_race_spec
from simworld.weave import is_in_dead_magic_zone, is_spellplague_active
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]
KillCharFn = Callable[[Character, str], None]
DeclareWarFn = Callable[[World, Faction, Faction, str, random.Random, EmitFn], object]

LIVING_RIGHTEOUS_GROUPS: frozenset[str] = frozenset({
    "Human",
    "Elf_HW",
    "Dwarf",
    "Dragonborn_Metallic",
    "Halfling",
    "Half_Elf",
    "Aasimar",
})


def is_settlement_lich_ruled(world: World, s: Settlement) -> bool:
    if not s.alive or s.ruler_id is None:
        return False
    r = world.characters.get(s.ruler_id)
    return bool(r and r.alive and r.is_lich)


def is_faction_lich_ruled(world: World, faction: Faction | None) -> bool:
    if faction is None or not faction.alive or faction.is_planar or faction.ruler_id is None:
        return False
    r = world.characters.get(faction.ruler_id)
    return bool(r and r.alive and r.is_lich)


def count_living_liches(world: World) -> int:
    return sum(
        1
        for s in world.living_settlements()
        if s.ruler_id is not None
        and (r := world.characters.get(s.ruler_id)) is not None
        and r.alive
        and r.is_lich
    )


def try_lichdom_ritual(
    world: World,
    s: Settlement,
    ruler: Character,
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
) -> bool:
    """
    Allow an aging mortal ruler with extreme ambition & cunning and high arcane mastery
    to attempt the forbidden Ritual of Lichdom (blocked during Spellplague / Dead Magic Zone).
    """
    if ruler.is_lich or ruler.is_chosen or not ruler.alive or not s.alive:
        return False
    if is_spellplague_active(world) or is_in_dead_magic_zone(world, s.x, s.y):
        return False

    spec = get_race_spec(ruler.subrace_id)
    if ruler.age < int(spec.lifespan_min * 0.72):
        return False
    if ruler.trait("ambition") < 0.82 or ruler.trait("cunning") < 0.80 or ruler.trait("empathy") > 0.35:
        return False
    if s.tech_level < 5.5:
        return False
    if count_living_liches(world) >= 2:
        return False

    # Mythic aging-year roll (~4.5% per eligible year as death approaches)
    if rng.random() > 0.045:
        return False

    # 22% chance the dark ritual consumes the caster; 78% chance they forge a Phylactery!
    if rng.random() < 0.22:
        kill_char_fn(ruler, "consumed by a botched Ritual of Lichdom")
        emit(
            "LICH_RITUAL_FAILED",
            7,
            f"FAILED LICHDOM: Aging ruler {ruler.name} of House {ruler.house} perished in necromantic fire "
            f"attempting to bind their soul to a Phylactery in {s.name}.",
            [ruler.id],
            s.id,
        )
        return False

    ruler.is_lich = True
    ruler.lich_year = world.year
    ruler.phylactery_settlement_id = s.id
    s.undead_ratio = round(max(s.undead_ratio, 0.14), 4)
    s.faith_level = round(max(0.0, s.faith_level - 35.0), 1)
    world.liches_ascended += 1

    fac = world.factions.get(s.faction_id)
    fac_name = fac.name if fac else s.name
    emit(
        "LICH_ASCENDED",
        10,
        f"UNDYING SOVEREIGN: Refusing the grave at age {ruler.age}, {ruler.name} of House {ruler.house} "
        f"({fac_name}) bound their soul to a Phylactery in {s.name}, ascending as an Immortal Lich Lord!",
        [ruler.id],
        s.id,
    )
    if rng.random() < 0.24:
        forge_legendary_artifact(
            world,
            settlement=s,
            creator=ruler,
            archetype=rng.choice(("Blade", "Crown", "Grimoire")),
            origin_deed="in the dark fire of Lichdom ascension",
            rng=rng,
            emit=emit,
            is_cursed=True,
        )
    return True


def attempt_ambition_lichdom(
    world: World,
    s: Settlement,
    char: Character,
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
) -> str:
    """Allow a Stage-3 SEEK_IMMORTALITY character (ruler OR non-ruler archmage) to attempt Lichdom.

    Returns 'ASCENDED', 'FAILED', or 'SKIPPED' (when Spellplague/Dead Magic/global Lich cap blocks it).
    """
    if char.is_lich or char.is_chosen or not char.alive or not s.alive:
        return "SKIPPED"
    if is_spellplague_active(world) or is_in_dead_magic_zone(world, s.x, s.y):
        return "SKIPPED"
    if count_living_liches(world) >= 2:
        return "SKIPPED"

    fail_chance = 0.24 + (0.12 if "HUBRIS" in char.flaws else 0.0) - (0.06 if "patient" in char.personality_traits else 0.0)
    if rng.random() < clamp(fail_chance, 0.12, 0.45):
        kill_char_fn(char, "consumed by a botched Ritual of Lichdom")
        emit(
            "LICH_RITUAL_FAILED",
            7,
            f"FAILED LICHDOM: Obsessed with defying death, {char.name} of House {char.house} perished in necromantic fire "
            f"attempting to bind their soul to a Phylactery in {s.name}.",
            [char.id],
            s.id,
        )
        return "FAILED"

    char.is_lich = True
    char.lich_year = world.year
    char.phylactery_settlement_id = s.id
    if s.ruler_id != char.id:
        old_ruler = world.characters.get(s.ruler_id) if s.ruler_id is not None else None
        if old_ruler and old_ruler.alive and not old_ruler.is_lich:
            old_ruler.role = "HEIR"
        s.ruler_id = char.id
        char.role = "RULER"
        fac = world.factions.get(s.faction_id)
        if fac and fac.capital_settlement_id == s.id:
            fac.ruler_id = char.id
            fac.ruling_house = char.house

    s.undead_ratio = round(max(s.undead_ratio, 0.16), 4)
    s.faith_level = round(max(0.0, s.faith_level - 35.0), 1)
    world.liches_ascended += 1
    fac = world.factions.get(s.faction_id)
    fac_name = fac.name if fac else s.name
    emit(
        "LICH_ASCENDED",
        10,
        f"UNDYING SOVEREIGN: Completing a lifelong quest to defy death, {char.name} of House {char.house} "
        f"({fac_name}) bound their soul to a Phylactery in {s.name}, ascending as an Immortal Lich Lord!",
        [char.id],
        s.id,
    )
    return "ASCENDED"


def handle_lich_battle_slaying(
    world: World,
    lich: Character,
    killer_label: str,
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
) -> bool:
    """
    When a Lich falls in open battle, Phylactery regeneration reforms them unless their Phylactery
    is already destroyed or fatally disrupted by an active Spellplague / Dead Magic Zone.
    Returns True if the Lich reformed (still alive), False if permanently destroyed.
    """
    phy_sid = lich.phylactery_settlement_id
    phy_town = world.settlements.get(phy_sid) if phy_sid is not None else None
    has_intact_phylactery = bool(phy_town and phy_town.alive and phy_town.ruler_id == lich.id)

    if not has_intact_phylactery:
        destroy_lich_permanently(
            world, lich, killer_label, f"slain without an intact Phylactery by {killer_label}", emit, kill_char_fn
        )
        return False

    # Spellplague / Dead Magic Zone weakens necromantic Phylactery tethers (50% chance regeneration fails!)
    assert phy_town is not None
    magic_disrupted = is_spellplague_active(world) or is_in_dead_magic_zone(world, phy_town.x, phy_town.y)
    if magic_disrupted and rng.random() < 0.50:
        destroy_lich_permanently(
            world,
            lich,
            killer_label,
            f"shattered when Weave disruption severed their Phylactery during battle with {killer_label}",
            emit,
            kill_char_fn,
        )
        return False

    lich.reformed_count += 1
    emit(
        "LICH_REFORMED",
        8,
        f"PHYLACTERY REGENERATION: Though struck down by {killer_label}, Lich Lord {lich.name} of House "
        f"{lich.house} reformed beside their hidden Phylactery in {phy_town.name} (reformed {lich.reformed_count}x)!",
        [lich.id],
        phy_town.id,
    )
    return True


def destroy_lich_permanently(
    world: World,
    lich: Character,
    slayer_label: str,
    cause: str,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
    actor_ids: list[int] | None = None,
) -> None:
    """Permanently shatter a Lich's Phylactery, ending their centuries-long undying reign."""
    if not lich.alive:
        return
    phy_sid = lich.phylactery_settlement_id or lich.settlement_id
    reign_years = max(1, world.year - (lich.lich_year or world.year))
    lich.phylactery_settlement_id = None
    kill_char_fn(lich, cause)
    world.liches_destroyed += 1

    s = world.settlements.get(phy_sid) if phy_sid is not None else None
    if s and s.alive:
        s.undead_ratio = round(max(0.0, s.undead_ratio - 0.42), 4)
        if s.undead_ratio < 0.50:
            s.is_necropolis = False

    actors = list(actor_ids) if actor_ids else []
    if lich.id not in actors:
        actors.append(lich.id)

    emit(
        "LICH_DESTROYED",
        10,
        f"PHYLACTERY SHATTERED: After {reign_years:,} years of undying rule, Lich Lord {lich.name} of "
        f"House {lich.house} was permanently destroyed by {slayer_label}!",
        actors,
        phy_sid,
    )
    if reign_years >= 60 and s is not None:
        from simworld.landmarks import apply_extreme_terrain_mutation

        local_rng = random.Random((world.seed ^ (lich.id * 9187) ^ (world.year * 31)) & 0xFFFFFFFF)
        apply_extreme_terrain_mutation(
            world,
            "BLIGHTED_OSSUARY",
            s.x,
            s.y,
            f"The shattering of Lich Lord {lich.name}'s phylactery after {reign_years:,} years of dread rule "
            f"tainted the earth outside {s.name}.",
            local_rng,
            emit,
            settlement_name=s.name,
            actor_ids=actors,
            settlement_id=phy_sid,
        )


def _step_lich_hunts_and_crusades(
    world: World,
    lich_sites: list[tuple[Settlement, Character]],
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
    declare_war_fn: DeclareWarFn,
) -> None:
    """Every 5 years, living coalitions declare Anti-Lich Crusades and Chosen/Heroes hunt Lich Phylacteries."""
    active_wars = [w for w in world.wars.values() if w.active]
    busy_fids: set[int] = set()
    for w in active_wars:
        busy_fids.add(w.attacker_faction_id)
        busy_fids.add(w.defender_faction_id)

    living_factions = sorted(world.living_factions(), key=lambda f: f.id)
    living_towns = world.living_settlements()

    for s, lich in lich_sites:
        if not lich.alive or not s.alive:
            continue
        lich_fac = world.factions.get(s.faction_id)
        if not lich_fac or not lich_fac.alive:
            continue
        reign = world.year - (lich.lich_year or world.year)

        # 1. Anti-Lich Coalition Crusade (when Necropolis rises and neighbors dread them)
        if s.is_necropolis and lich_fac.id not in busy_fids and len(active_wars) < 4:
            crusaders = [
                f
                for f in living_factions
                if f.id != lich_fac.id
                and f.id not in busy_fids
                and not f.has_infernal_pact
                and not is_faction_lich_ruled(world, f)
                and get_or_create_relation(world, f.id, lich_fac.id).status == DiplomacyStatus.NEUTRAL
                and get_or_create_relation(world, f.id, lich_fac.id).score <= -55.0
            ]
            if crusaders and rng.random() < 0.14:
                leader = rng.choice(crusaders)
                emit(
                    "ANTI_LICH_CRUSADE",
                    8,
                    f"ANTI-LICH CRUSADE: Horrified by the growing Necropolis of {s.name}, {leader.name} "
                    f"rallied living realms to destroy Lich Lord {lich.name}!",
                    [cid for cid in (leader.ruler_id, lich.id) if cid is not None],
                    s.id,
                )
                declare_war_fn(world, leader, lich_fac, "anti_lich_crusade", rng, emit)
                busy_fids.add(leader.id)
                busy_fids.add(lich_fac.id)

        # 2. Hero Quest / Mortal Chosen Phylactery Hunt (allows 500-2,500y reigns before an epic downfall!)
        if reign < 120:
            continue
        heroes: list[tuple[float, Character, Settlement]] = []
        for hs in living_towns:
            if hs.faction_id == lich_fac.id or hs.ruler_id is None or hs.has_infernal_pact:
                continue
            hc = world.characters.get(hs.ruler_id)
            if not hc or not hc.alive or hc.is_lich:
                continue
            if hc.is_chosen or (hc.trait("courage") >= 0.80 and hc.trait("cunning") >= 0.72):
                score = (1.6 if hc.is_chosen else 1.0) + hc.trait("courage") + hc.trait("cunning")
                heroes.append((score, hc, hs))

        if not heroes:
            continue
        heroes.sort(key=lambda item: item[0], reverse=True)
        _, best_hero, hero_town = heroes[0]

        # Base mythic chance per 5-year cycle so a Dread Lich can rule 1,000-2,500+ years before downfall!
        magic_weak = is_spellplague_active(world) or is_in_dead_magic_zone(world, s.x, s.y)
        hunt_prob = 0.0022 + min(0.008, reign / 250000.0)
        if best_hero.is_chosen:
            hunt_prob *= 2.4
        if magic_weak:
            hunt_prob *= 2.5
        if rng.random() < clamp(hunt_prob, 0.002, 0.055):
            title = "Mortal Chosen" if best_hero.is_chosen else "Legendary Hero"
            slayer = f"{title} {best_hero.name} of House {best_hero.house} ({hero_town.name})"
            destroy_lich_permanently(
                world,
                lich,
                slayer_label=slayer,
                cause=f"Phylactery shattered in a heroic raid led by {slayer}",
                emit=emit,
                kill_char_fn=kill_char_fn,
                actor_ids=[best_hero.id],
            )


def update_lichdom_year(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
    declare_war_fn: DeclareWarFn,
) -> None:
    """
    Yearly Necropolis transformation, living-realm diplomatic dread, and 5-year Hero/Coalition Lich Hunts.
    """
    living = world.living_settlements()
    lich_sites: list[tuple[Settlement, Character]] = []
    lich_faction_ids: set[int] = set()

    for s in living:
        ruler = world.characters.get(s.ruler_id) if s.ruler_id else None
        if ruler and ruler.alive and ruler.is_lich:
            lich_sites.append((s, ruler))
            lich_faction_ids.add(s.faction_id)
            # Gradual Necropolis transformation over ~160-180 years
            s.undead_ratio = round(min(1.0, s.undead_ratio + 0.0055), 4)
            s.faith_level = round(max(0.0, s.faith_level - 1.5), 1)
            if s.undead_ratio >= 0.50 and not s.is_necropolis:
                s.is_necropolis = True
                emit(
                    "NECROPOLIS_RISEN",
                    9,
                    f"NECROPOLIS RISEN: Under Lich Lord {ruler.name}'s undying gaze, {s.name} crossed the pale—"
                    f"more than half its citizens now walk as tireless undead, immune to famine and plague!",
                    [ruler.id],
                    s.id,
                )
        elif s.undead_ratio > 0.0:
            s.undead_ratio = round(max(0.0, s.undead_ratio - 0.025), 4)
            if s.undead_ratio < 0.25:
                s.is_necropolis = False

    if not lich_sites:
        return

    # Living righteous realms grow steadily more hostile toward Lich dominions
    if world.year % 5 == 0:
        living_factions = world.living_factions()
        for lfid in sorted(lich_faction_ids):
            for other in living_factions:
                if other.id == lfid or other.id in lich_faction_ids or other.has_infernal_pact:
                    continue
                ogrp = get_diplomacy_group(other.subrace_id)
                if ogrp in LIVING_RIGHTEOUS_GROUPS:
                    rel = get_or_create_relation(world, lfid, other.id)
                    rel.score = round(max(-100.0, rel.score - 8.5), 2)
                    if rel.status == DiplomacyStatus.ALLIED and rel.score < 15.0:
                        rel.status = DiplomacyStatus.NEUTRAL

        _step_lich_hunts_and_crusades(world, lich_sites, rng, emit, kill_char_fn, declare_war_fn)
