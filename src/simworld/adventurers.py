"""Micro-Scale Cross-Race Adventuring Parties (3-5 D&D Heroes, Multiple Concurrent Parties, Tiers 1-4)."""

from __future__ import annotations

import math
import random
from typing import Callable

from simworld.celestials import purify_tiles_around
from simworld.dnd_classes import assign_dnd_class, get_class_spec
from simworld.knowledge import TECH_CATALOG, recompute_settlement_derived_stats
from simworld.lichdom import destroy_lich_permanently
from simworld.models import AdventuringParty, Character, Settlement, World
from simworld.races import get_race_spec
from simworld.weave import is_in_dead_magic_zone, is_spellplague_active
from simworld.worldgen import clamp, generate_house_name, spawn_character

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]
KillCharFn = Callable[[Character, str], None]

MAX_ACTIVE_PARTIES = 5

PARTY_PREFIXES: tuple[str, ...] = (
    "The Silver",
    "The Ashen",
    "Company of the",
    "Vanguard of",
    "The Iron",
    "The Gilded",
    "Wardens of",
    "The Crimson",
    "Seekers of",
    "The Starlit",
    "Order of the",
    "The Emerald",
)

PARTY_SUFFIXES: tuple[str, ...] = (
    "Blades",
    "Lanterns",
    "Compass",
    "Dawn",
    "Wyrmslayers",
    "Crown",
    "Aegis",
    "Horizon",
    "Banners",
    "Oath",
    "Heralds",
    "Ember",
)

ROLE_TEMPLATES: tuple[tuple[str, ...], ...] = (
    ("Frontline", "Arcane", "Divine"),
    ("Frontline", "Scout", "Arcane", "Divine"),
    ("Frontline", "Frontline", "Scout", "Arcane", "Divine"),
    ("Frontline", "Scout", "Arcane", "Support"),
    ("Frontline", "Scout", "Divine", "Support", "Arcane"),
)


def _party_members(world: World, party: AdventuringParty) -> list[Character]:
    return [
        c
        for cid in party.member_ids
        if (c := world.characters.get(cid)) is not None and c.alive
    ]


def _party_avg_level(members: list[Character]) -> float:
    if not members:
        return 1.0
    return sum(m.level for m in members) / len(members)


def _tier_for_level(avg_level: float) -> int:
    if avg_level >= 16.0:
        return 4
    if avg_level >= 11.0:
        return 3
    if avg_level >= 5.0:
        return 2
    return 1


def _generate_party_name(rng: random.Random, used: set[str]) -> str:
    for _ in range(25):
        cand = f"{rng.choice(PARTY_PREFIXES)} {rng.choice(PARTY_SUFFIXES)}"
        if cand not in used:
            return cand
    return f"The Free Company {len(used) + 1}"


def serialize_active_parties(world: World) -> list[dict[str, object]]:
    """Compact snapshot list of active Adventuring Parties for Web Visualizer 2D canvas rendering."""
    out: list[dict[str, object]] = []
    for p in sorted((pt for pt in world.adventuring_parties.values() if pt.active), key=lambda pt: pt.id):
        members = _party_members(world, p)
        if not members:
            continue
        avg_lv = round(_party_avg_level(members), 1)
        out.append(
            {
                "id": p.id,
                "name": p.name,
                "x": round(p.x, 1),
                "y": round(p.y, 1),
                "targetX": round(p.target_x, 1),
                "targetY": round(p.target_y, 1),
                "avgLevel": avg_lv,
                "tier": p.quest_tier,
                "questType": p.quest_type,
                "questLabel": p.quest_label,
                "questsCompleted": p.quests_completed,
                "members": [
                    {
                        "name": m.name,
                        "race": m.race,
                        "cls": m.dnd_class,
                        "level": m.level,
                    }
                    for m in members
                ],
            }
        )
    return out


def _pick_quest_for_party(
    world: World,
    party: AdventuringParty,
    members: list[Character],
    rng: random.Random,
) -> None:
    """
    Assign a tiered quest:
      - Tier 1-2 (Lv 1-10): Local Dungeon Delves & Apex Monster Hunts
      - Tier 3-4 (Lv 11-20): World-Threat Quests (Lich Phylactery Hunts, Abyssal Rift Assaults,
        Lost Tech Ruin Excavations, Shadow Cell Raids)
    """
    avg_lv = _party_avg_level(members)
    tier = _tier_for_level(avg_lv)
    party.quest_tier = tier

    # Tier 3-4: World-Threat Quests!
    if tier >= 3:
        # 1. Hunt an active Undying Lich Lord's Phylactery
        lich_towns = [
            s
            for s in world.living_settlements()
            if s.ruler_id is not None
            and (r := world.characters.get(s.ruler_id)) is not None
            and r.alive
            and r.is_lich
        ]
        if lich_towns and rng.random() < 0.45:
            lt = rng.choice(lich_towns)
            lr = world.characters[lt.ruler_id]
            party.quest_type = "LICH_HUNT"
            party.quest_label = f"Hunt Lich Lord {lr.name} in {lt.name}"
            party.quest_target_id = lt.id
            party.target_x = lt.x
            party.target_y = lt.y
            return

        # 2. Assault an active Abyssal Rift
        active_rifts = [r for r in world.abyssal_rifts.values() if r.active]
        if active_rifts and rng.random() < 0.55:
            rift = rng.choice(active_rifts)
            party.quest_type = "RIFT_ASSAULT"
            party.quest_label = f"Assault Abyssal Rift ({rift.x}, {rift.y})"
            party.quest_target_id = rift.id
            party.target_x = float(rift.x)
            party.target_y = float(rift.y)
            return

        # 3. Excavate a civilization-wide lost technology from buried ruins
        if world.lost_techs:
            ruin_regions = [r for r in world.regions.values() if r.buried_techs & world.lost_techs]
            if ruin_regions:
                reg = rng.choice(ruin_regions)
                party.quest_type = "RUIN_EXCAVATION"
                party.quest_label = f"Recover Lost Lore in {reg.name}"
                party.quest_target_id = reg.id
                party.target_x = reg.x
                party.target_y = reg.y
                return

        # 4. Dismantle a Cult of the Wyrm or Black Network Shadow Cell
        dark_cells: list[tuple[str, Settlement]] = []
        for oid in ("cult_of_the_wyrm", "black_network"):
            order = world.shadow_orders.get(oid)
            if order:
                for sid in sorted(order.cell_settlement_ids):
                    st = world.settlements.get(sid)
                    if st and st.alive:
                        dark_cells.append((oid, st))
        if dark_cells and rng.random() < 0.55:
            oid, st = rng.choice(dark_cells)
            oname = world.shadow_orders[oid].short_label
            party.quest_type = "SHADOW_RAID"
            party.quest_label = f"Purge {oname} cell in {st.name}"
            party.quest_target_id = f"{oid}:{st.id}"
            party.target_x = st.x
            party.target_y = st.y
            return

    # Tier 1-2 (and peaceful Tier 3-4 fallback): Apex Monster Hunts & Local Dungeon Delves
    if world.eco_zones and rng.random() < 0.50:
        hunts: list[tuple[float, str, str]] = []
        for zid, zone in world.eco_zones.items():
            for sp, val in zone.apex_populations.items():
                if sp not in world.extinct_species and val >= 52.0:
                    hunts.append((val, zid, sp))
        if hunts:
            hunts.sort(key=lambda item: item[0], reverse=True)
            _, zid, sp = rng.choice(hunts[: min(6, len(hunts))])
            zone = world.eco_zones[zid]
            party.quest_type = "APEX_HUNT"
            party.quest_label = f"Hunt {sp} in {zid.replace('_', ' ')}"
            party.quest_target_id = f"{zid}:{sp}"
            party.target_x = zone.center_x
            party.target_y = zone.center_y
            return

    # Local Dungeon / Ancient Vault Delve
    home = world.settlements.get(party.home_settlement_id)
    hx = home.x if home else party.x
    hy = home.y if home else party.y
    tx = clamp(hx + rng.uniform(-14.0, 14.0), 2.0, world.map_width - 3.0)
    ty = clamp(hy + rng.uniform(-14.0, 14.0), 2.0, world.map_height - 3.0)
    party.quest_type = "DUNGEON_DELVE"
    party.quest_label = "Delve Ancient Vault" if tier >= 3 else "Clear Frontier Dungeon"
    party.quest_target_id = None
    party.target_x = round(tx, 1)
    party.target_y = round(ty, 1)


def _try_form_party(
    world: World,
    rng: random.Random,
    emit: EmitFn,
) -> AdventuringParty | None:
    """Form a new cross-race Adventuring Party (3-5 heroes across 12 D&D classes) in a lively tavern hub."""
    active_count = sum(1 for p in world.adventuring_parties.values() if p.active)
    if active_count >= MAX_ACTIVE_PARTIES:
        return None

    living = sorted(world.living_settlements(), key=lambda s: s.id)
    if not living:
        return None

    # Prefer prosperous, coastal, or cosmopolitan settlements as tavern gathering points
    hubs = sorted(living, key=lambda s: (s.population + (250 if s.race == "Half-Elf" else 0)), reverse=True)
    home = rng.choice(hubs[: min(6, len(hubs))])

    # Build cross-race pool from all living settlements + emerged minorities so parties are genuinely multi-racial!
    subrace_pool = sorted({s.subrace_id for s in living})
    for s in living:
        if s.minority_race:
            subrace_pool.append(s.minority_race)
    subrace_pool = sorted(set(subrace_pool))

    role_template = rng.choice(ROLE_TEMPLATES)
    party_size = len(role_template)  # 3, 4, or 5
    chosen_subraces: list[str] = []
    if len(subrace_pool) >= party_size:
        chosen_subraces = rng.sample(subrace_pool, party_size)
    else:
        chosen_subraces = list(subrace_pool)
        while len(chosen_subraces) < party_size:
            chosen_subraces.append(rng.choice(subrace_pool))
        rng.shuffle(chosen_subraces)

    members: list[Character] = []
    used_classes: set[str] = set()
    for role_slot, sr_id in zip(role_template, chosen_subraces):
        rspec = get_race_spec(sr_id)
        age = max(18, int(rspec.lifespan_min * rng.uniform(0.22, 0.36)))
        hero = spawn_character(
            world,
            house="Freeband",
            subrace_id=sr_id,
            age=age,
            parent_id=None,
            settlement_id=home.id,
            role="ADVENTURER",
            rng=rng,
        )
        # Re-roll class guided by party role slot so parties have balanced D&D composition
        for _ in range(4):
            cand_cls = assign_dnd_class(hero.traits, sr_id, rng, preferred_role=role_slot)
            if cand_cls not in used_classes:
                hero.dnd_class = cand_cls
                break
        used_classes.add(hero.dnd_class)
        hero.level = rng.randint(1, 3)
        members.append(hero)

    pid = world.allocate_party_id()
    used_names = {p.name for p in world.adventuring_parties.values()}
    pname = _generate_party_name(rng, used_names)
    party = AdventuringParty(
        id=pid,
        name=pname,
        member_ids=[m.id for m in members],
        home_settlement_id=home.id,
        x=home.x,
        y=home.y,
        target_x=home.x,
        target_y=home.y,
        quest_type="DUNGEON_DELVE",
        quest_label="Gathering at tavern",
        founded_year=world.year,
        active=True,
    )
    _pick_quest_for_party(world, party, members, rng)
    world.adventuring_parties[pid] = party

    roster_str = ", ".join(f"{m.name} ({m.race} {m.dnd_class})" for m in members)
    emit(
        "PARTY_FORMED",
        7 if len({m.race for m in members}) >= 3 else 6,
        f"ADVENTURING PARTY FORMED: {pname} gathered in {home.name} — {roster_str} — setting out to "
        f"{party.quest_label}!",
        [m.id for m in members],
        home.id,
    )
    return party


def _resolve_party_quest(
    world: World,
    party: AdventuringParty,
    members: list[Character],
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
) -> None:
    """Resolve an arrived party's quest using D&D class synergy, level, and Weave state."""
    avg_lv = _party_avg_level(members)
    tier = party.quest_tier
    qtype = party.quest_type

    magic_dead = is_spellplague_active(world) or is_in_dead_magic_zone(world, party.x, party.y)
    has_cleric = any(m.dnd_class == "Cleric" for m in members)
    has_bard = any(m.dnd_class == "Bard" for m in members)
    has_paladin = any(m.dnd_class == "Paladin" for m in members)
    has_druid = any(m.dnd_class == "Druid" for m in members)

    # Effective party power
    synergy = 0.0
    for m in members:
        cspec = get_class_spec(m.dnd_class)
        contrib = 0.05
        if qtype in cspec.quest_tags:
            contrib += 0.08
        if cspec.is_arcane and magic_dead:
            contrib -= 0.07  # Wizards/Sorcerers/Warlocks struggle inside Dead Magic Zones / Spellplague!
        synergy += contrib

    if has_bard:
        synergy += 0.12
    difficulty = {
        "DUNGEON_DELVE": 0.24,
        "APEX_HUNT": 0.30,
        "RUIN_EXCAVATION": 0.42,
        "SHADOW_RAID": 0.40,
        "RIFT_ASSAULT": 0.56,
        "LICH_HUNT": 0.62,
    }.get(qtype, 0.32)

    success_prob = clamp(0.46 + (avg_lv * 0.024) + synergy - difficulty, 0.18, 0.92)
    home = world.settlements.get(party.home_settlement_id)
    actor_ids = [m.id for m in members]

    if rng.random() < success_prob:
        # VICTORY! Apply macro-world impact and level up surviving heroes
        party.quests_completed += 1
        lv_gain = 2 if tier <= 2 else (2 if rng.random() < 0.55 else 1)
        for m in members:
            m.level = min(20, m.level + lv_gain)

        reward_note = ""
        impact = 7 if tier <= 2 else 8

        if qtype == "DUNGEON_DELVE":
            if home and home.alive:
                relic_gain = 2 + tier
                home.relics += relic_gain
                home.food = min(max(400.0, home.population * 3.0), home.food + 120.0 * tier)
                recompute_settlement_derived_stats(home)
                reward_note = f"returning +{relic_gain} relics and supplies to {home.name}"
            else:
                reward_note = "recovering ancient treasure"

        elif qtype == "APEX_HUNT" and isinstance(party.quest_target_id, str) and ":" in party.quest_target_id:
            zid, sp = party.quest_target_id.split(":", 1)
            zone = world.eco_zones.get(zid)
            if zone and sp in zone.apex_populations and zone.apex_populations[sp] > 0.0:
                cull = rng.uniform(16.0, 26.0)
                zone.apex_populations[sp] = round(max(0.0, zone.apex_populations[sp] - cull), 1)
                reward_note = f"slaying rampaging {sp} in {zid.replace('_', ' ')} (now {int(zone.apex_populations[sp])}/100)"
            else:
                reward_note = f"clearing {sp} hunting grounds"

        elif qtype == "RUIN_EXCAVATION" and isinstance(party.quest_target_id, int):
            reg = world.regions.get(party.quest_target_id)
            recovered_set = (reg.buried_techs & world.lost_techs) if reg else set()
            if recovered_set and home and home.alive:
                tid = sorted(recovered_set)[0]
                world.lost_techs.discard(tid)
                reg.buried_techs.discard(tid)
                home.known_techs.add(tid)
                recompute_settlement_derived_stats(home)
                tlabel = TECH_CATALOG[tid].label if tid in TECH_CATALOG else tid
                impact = 9
                reward_note = f"rediscovering lost {tlabel} for {home.name}"
                emit(
                    "TECH_REDISCOVERED",
                    9,
                    f"LOST LORE RECOVERED BY HEROES: {party.name} delved the ruins of {reg.name} and returned "
                    f"the lost secrets of {tlabel} to {home.name}!",
                    actor_ids,
                    home.id,
                )
            else:
                reward_note = "mapping ancient buried vaults"

        elif qtype == "RIFT_ASSAULT" and isinstance(party.quest_target_id, int):
            rift = world.abyssal_rifts.get(party.quest_target_id)
            if rift and rift.active:
                dmg = rng.uniform(220.0, 380.0) * (1.25 if (has_paladin or has_cleric) else 1.0)
                rift.strength -= dmg
                if has_cleric or has_paladin or has_druid:
                    purify_tiles_around(world, rift.x, rift.y, 4.5, emit, f"adventuring party {party.name}", actor_ids)
                if rift.strength <= 0.0:
                    rift.strength = 0.0
                    rift.active = False
                    rift.closed_year = world.year
                    rift.closed_by = f"Adventuring Party {party.name}"
                    impact = 9
                    reward_note = f"sealing Abyssal Rift ({rift.x}, {rift.y})"
                    emit(
                        "ABYSSAL_RIFT_CLOSED",
                        10,
                        f"HEROIC RIFT SEALED: Tier-{tier} party {party.name} fought through the Abyssal Horde "
                        f"and sealed Rift ({rift.x}, {rift.y})!",
                        actor_ids,
                        None,
                    )
                else:
                    reward_note = f"crippling Abyssal Rift ({rift.x}, {rift.y}) down to {int(rift.strength)}"
            else:
                reward_note = "cleansing lingering abyssal spawn"

        elif qtype == "LICH_HUNT" and isinstance(party.quest_target_id, int):
            lt = world.settlements.get(party.quest_target_id)
            lr = world.characters.get(lt.ruler_id) if (lt and lt.ruler_id) else None
            if lt and lt.alive and lr and lr.alive and lr.is_lich:
                impact = 9
                destroy_lich_permanently(
                    world,
                    lr,
                    slayer_label=f"adventuring party {party.name}",
                    cause=f"Phylactery shattered by adventuring party {party.name}",
                    emit=emit,
                    kill_char_fn=kill_char_fn,
                    actor_ids=actor_ids,
                )
                reward_note = f"shattering Lich Lord {lr.name}'s Phylactery in {lt.name}"
            else:
                reward_note = "purging undead remnants"

        elif qtype == "SHADOW_RAID" and isinstance(party.quest_target_id, str) and ":" in party.quest_target_id:
            oid, sid_str = party.quest_target_id.split(":", 1)
            sid = int(sid_str)
            order = world.shadow_orders.get(oid)
            st = world.settlements.get(sid)
            if order and sid in order.cell_settlement_ids:
                order.cell_settlement_ids.discard(sid)
                order.cells_purged += 1
                order.influence = round(max(10.0, order.influence - 10.0), 1)
                reward_note = f"dismantling the {order.short_label} cell in {st.name if st else 'the city'}"
                emit(
                    "SHADOW_CELL_PURGED",
                    7,
                    f"HEROIC RAID: Adventuring party {party.name} exposed and dismantled a covert "
                    f"{order.short_label} cell in {st.name if st else 'the realm'}!",
                    actor_ids,
                    sid,
                )
            else:
                reward_note = "exposing shadow informants"

        emit(
            "QUEST_COMPLETED",
            impact,
            f"QUEST TRIUMPH: {party.name} (Avg Lv {int(round(_party_avg_level(members)))}) completed '{party.quest_label}', "
            f"{reward_note}!",
            actor_ids,
            home.id if (home and home.alive) else None,
        )

        # Check Legendary Retirement (Lv 16+ or 6+ completed quests!)
        if _party_avg_level(members) >= 16.0 or party.quests_completed >= 6:
            _retire_legendary_party(world, party, members, rng, emit)
            return

        _pick_quest_for_party(world, party, members, rng)
        return

    # FAILURE -> TPK Risk (halved by Cleric healing!) or single fallen hero
    tpk_prob = (0.42 if tier >= 3 else 0.20) * (0.50 if has_cleric else 1.0)
    if rng.random() < tpk_prob or len(members) <= 2:
        for m in members:
            kill_char_fn(m, f"fell in a Total Party Kill during '{party.quest_label}'")
        party.active = False
        party.disbanded_year = world.year
        party.outcome = "TPK"
        emit(
            "PARTY_TPK",
            8,
            f"TOTAL PARTY KILL: {party.name} (Tier {tier}, Avg Lv {int(round(avg_lv))}) perished to the last hero "
            f"while attempting '{party.quest_label}'!",
            actor_ids,
            None,
        )
        return

    # Partial defeat: lose one hero and regroup on a safer quest
    fallen = rng.choice(members)
    kill_char_fn(fallen, f"slain during '{party.quest_label}'")
    survivors = [m for m in members if m.alive]
    party.member_ids = [m.id for m in survivors]
    _pick_quest_for_party(world, party, survivors, rng)


def _retire_legendary_party(
    world: World,
    party: AdventuringParty,
    members: list[Character],
    rng: random.Random,
    emit: EmitFn,
) -> None:
    """Retire a legendary high-level party; their top hero can ascend as a Noble Founder / Ruler!"""
    party.active = False
    party.disbanded_year = world.year
    party.outcome = "RETIRED"

    leader = max(members, key=lambda m: (m.level, m.trait("courage") + m.trait("empathy")))
    home = world.settlements.get(party.home_settlement_id)
    if home is None or not home.alive:
        living = world.living_settlements()
        home = living[0] if living else None

    if home is not None and home.alive:
        home.relics += 4
        home.fortification = round(min(1.0, home.fortification + 0.22), 3)
        recompute_settlement_derived_stats(home)

        cur_ruler = world.characters.get(home.ruler_id) if home.ruler_id else None
        # Legendary hero (Lv 15+) may claim leadership of a frontier city without a Lich or Chosen ruler
        if (
            leader.level >= 15
            and (cur_ruler is None or (not cur_ruler.is_lich and not cur_ruler.is_chosen and cur_ruler.level < leader.level - 4))
            and rng.random() < 0.45
        ):
            new_house = generate_house_name(rng, set(world.house_founding_years.keys()))
            world.house_founding_years[new_house] = world.year
            leader.house = new_house
            leader.role = "RULER"
            leader.settlement_id = home.id
            home.ruler_id = leader.id
            emit(
                "HERO_RETIRED",
                8,
                f"LEGENDARY HERO ASCENDS: Retiring after {party.quests_completed} quests with {party.name}, "
                f"Lv {leader.level} {leader.race} {leader.dnd_class} {leader.name} founded House {new_house} "
                f"and took the throne of {home.name}!",
                [leader.id],
                home.id,
            )
            return

    emit(
        "HERO_RETIRED",
        8,
        f"LEGENDS RETIRE: Having completed {party.quests_completed} heroic quests, {party.name} "
        f"(led by Lv {leader.level} {leader.race} {leader.dnd_class} {leader.name}) retired in glory, "
        f"bequeathing relics and lore to {home.name if home else 'the realm'}!",
        [m.id for m in members],
        home.id if home else None,
    )


def update_adventuring_parties(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
) -> None:
    """Yearly tick for multiple concurrent cross-race Adventuring Parties (travel, quests, aging & formation)."""
    # 1. Advance existing active parties (at most 5 -> ultra-fast O(5)!)
    for party in sorted((p for p in world.adventuring_parties.values() if p.active), key=lambda p: p.id):
        members = _party_members(world, party)
        if not members:
            party.active = False
            party.disbanded_year = world.year
            party.outcome = "DISBANDED"
            continue

        # Age adventurers softly (skip mortality on long-lived races; retire if veteran elderly)
        for m in members:
            m.age += 1
            rspec = get_race_spec(m.subrace_id)
            if m.age >= rspec.lifespan_max:
                kill_char_fn(m, "old age on the open road")

        members = _party_members(world, party)
        if not members:
            party.active = False
            party.disbanded_year = world.year
            party.outcome = "AGED_OUT"
            continue

        # Move toward quest destination on the 60x60 grid
        dx = party.target_x - party.x
        dy = party.target_y - party.y
        dist = math.hypot(dx, dy)
        step_speed = 8.5
        if dist <= step_speed:
            party.x = party.target_x
            party.y = party.target_y
            _resolve_party_quest(world, party, members, rng, emit, kill_char_fn)
        else:
            party.x = round(party.x + (dx / dist) * step_speed, 2)
            party.y = round(party.y + (dy / dist) * step_speed, 2)

    # 2. Periodically recruit new cross-race parties when slots are open
    if world.year >= 10 and world.year % 4 == 0:
        active_count = sum(1 for p in world.adventuring_parties.values() if p.active)
        if active_count < MAX_ACTIVE_PARTIES and rng.random() < 0.42:
            _try_form_party(world, rng, emit)
