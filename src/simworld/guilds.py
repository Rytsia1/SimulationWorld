"""Independent Guilds, Organizations & Institutions: 8 Supra-Kingdom Archetypes, Politics, Rivalries & Records."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Callable

from simworld.abilities import ensure_subclass
from simworld.ecology import get_eco_zone
from simworld.models import (
    Biome,
    Character,
    GuildOrganization,
    Settlement,
    World,
)
from simworld.pantheon import purge_apocalyptic_cult
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]
KillCharFn = Callable[[Character, str], None]

MAX_ACTIVE_GUILDS = 10

_LEADER_NAMES: tuple[str, ...] = (
    "Alaric", "Lyra", "Theron", "Seraphina", "Garrick", "Nyx", "Caelum", "Vesper",
    "Elowen", "Baelen", "Kira", "Orin", "Zara", "Cassian", "Isadora", "Ronan",
    "Mira", "Valeria", "Dorian", "Freya", "Quillan", "Talia", "Ulric", "Delphine",
)


@dataclass(frozen=True, slots=True)
class GuildTypeSpec:
    guild_type: str
    label: str
    domain_focus: str
    names: tuple[str, ...]
    base_reputation: float
    base_resources: float
    natural_allies: tuple[str, ...]
    natural_rivals: tuple[str, ...]


GUILD_CATALOG: dict[str, GuildTypeSpec] = {
    "ADVENTURERS_GUILD": GuildTypeSpec(
        guild_type="ADVENTURERS_GUILD",
        label="Adventurers Guild",
        domain_focus="Quest & Exploration",
        names=("The Compass & Lantern Guild", "Vanguard Charter Hall", "The Wayfarers' Compact"),
        base_reputation=32.0,
        base_resources=130.0,
        natural_allies=("MERCHANT_GUILD", "MAGES_GUILD"),
        natural_rivals=("THIEVES_GUILD", "ASSASSIN_BROTHERHOOD"),
    ),
    "MERCHANT_GUILD": GuildTypeSpec(
        guild_type="MERCHANT_GUILD",
        label="Merchant Guild",
        domain_focus="Economy & Trade",
        names=("The Gilded Scales Consortium", "Ironcoin Trade League", "The Sovereign Caravan Guild"),
        base_reputation=20.0,
        base_resources=260.0,
        natural_allies=("ADVENTURERS_GUILD",),
        natural_rivals=("THIEVES_GUILD", "DRUID_CIRCLE"),
    ),
    "MAGES_GUILD": GuildTypeSpec(
        guild_type="MAGES_GUILD",
        label="Mages Guild",
        domain_focus="Magic & Research",
        names=("The Astral Conclave of Archmages", "Collegium of the Silver Weave", "The Arcane Directorate"),
        base_reputation=18.0,
        base_resources=180.0,
        natural_allies=("ADVENTURERS_GUILD",),
        natural_rivals=("RELIGIOUS_ORDER", "ASSASSIN_BROTHERHOOD"),
    ),
    "THIEVES_GUILD": GuildTypeSpec(
        guild_type="THIEVES_GUILD",
        label="Thieves Guild",
        domain_focus="Crime & Espionage",
        names=("The Velvet Keys", "Shadowmarket Syndicate", "The Hollow Coin Guild"),
        base_reputation=-38.0,
        base_resources=170.0,
        natural_allies=("ASSASSIN_BROTHERHOOD",),
        natural_rivals=("MERCHANT_GUILD", "KNIGHTLY_ORDER", "ADVENTURERS_GUILD"),
    ),
    "KNIGHTLY_ORDER": GuildTypeSpec(
        guild_type="KNIGHTLY_ORDER",
        label="Knightly Order",
        domain_focus="Military & Honor",
        names=("Order of the Dawnblade", "Knights of the Iron Oath", "The Silver Bastion Order"),
        base_reputation=45.0,
        base_resources=160.0,
        natural_allies=("RELIGIOUS_ORDER", "ADVENTURERS_GUILD"),
        natural_rivals=("ASSASSIN_BROTHERHOOD", "THIEVES_GUILD"),
    ),
    "ASSASSIN_BROTHERHOOD": GuildTypeSpec(
        guild_type="ASSASSIN_BROTHERHOOD",
        label="Assassin Brotherhood",
        domain_focus="Politics & Regicide",
        names=("The Pale Blade Brotherhood", "Order of the Silent Mask", "The Obsidian Needle"),
        base_reputation=-62.0,
        base_resources=150.0,
        natural_allies=("THIEVES_GUILD",),
        natural_rivals=("KNIGHTLY_ORDER", "RELIGIOUS_ORDER", "MAGES_GUILD"),
    ),
    "DRUID_CIRCLE": GuildTypeSpec(
        guild_type="DRUID_CIRCLE",
        label="Druid Circle",
        domain_focus="Ecology & Nature",
        names=("Circle of the Silver Bough", "Wardens of the Deep Root", "The Verdant Covenant"),
        base_reputation=28.0,
        base_resources=110.0,
        natural_allies=("RELIGIOUS_ORDER",),
        natural_rivals=("MERCHANT_GUILD", "THIEVES_GUILD"),
    ),
    "RELIGIOUS_ORDER": GuildTypeSpec(
        guild_type="RELIGIOUS_ORDER",
        label="Religious Order",
        domain_focus="Religion & Divine Influence",
        names=("Templars of the Unbroken Seal", "The Sacred Choir Militant", "Order of the Eternal Flame"),
        base_reputation=36.0,
        base_resources=155.0,
        natural_allies=("KNIGHTLY_ORDER", "DRUID_CIRCLE"),
        natural_rivals=("MAGES_GUILD", "ASSASSIN_BROTHERHOOD", "THIEVES_GUILD"),
    ),
}

ALL_GUILD_TYPES: tuple[str, ...] = tuple(GUILD_CATALOG.keys())


def _record_guild_history(g: GuildOrganization, year: int, event: str, detail: str) -> None:
    """Append a concise milestone to a guild's permanent historical_records (capped at 28 key milestones)."""
    if len(g.historical_records) >= 28:
        # Keep founding + most recent 26 milestones
        g.historical_records = [g.historical_records[0], *g.historical_records[-26:]]
    g.historical_records.append({"year": year, "event": event, "detail": detail})


def _pick_hq_for_type(world: World, guild_type: str, rng: random.Random) -> Settlement | None:
    living = world.living_settlements()
    if not living:
        return None
    if guild_type == "MAGES_GUILD":
        pool = [s for s in living if s.has_academy or s.arcane_level >= 1.5]
        return rng.choice(pool) if pool else rng.choice(living)
    if guild_type == "DRUID_CIRCLE":
        pool = [s for s in living if s.biome in (Biome.FOREST, Biome.PLAINS)]
        return rng.choice(pool) if pool else rng.choice(living)
    if guild_type == "MERCHANT_GUILD":
        pool = [s for s in living if s.biome == Biome.COASTAL or s.population >= 180]
        return rng.choice(pool) if pool else rng.choice(living)
    if guild_type in ("RELIGIOUS_ORDER", "KNIGHTLY_ORDER"):
        pool = [s for s in living if not s.is_apocalyptic_cult and s.faith_level >= 40.0]
        return rng.choice(pool) if pool else rng.choice(living)
    return rng.choice(living)


def found_guild(
    world: World,
    guild_type: str,
    hq: Settlement,
    rng: random.Random,
    emit: EmitFn | None = None,
) -> GuildOrganization | None:
    """Found a new independent Guild/Organization anchored at hq, able to expand across kingdoms."""
    spec = GUILD_CATALOG.get(guild_type)
    if spec is None or not hq.alive:
        return None

    used_names = {g.name for g in world.guilds.values()}
    name = next((n for n in spec.names if n not in used_names), f"{spec.names[0]} of {hq.name}")
    gid = world.allocate_guild_id()
    leader_name = f"{rng.choice(_LEADER_NAMES)} ({hq.race})"

    deity_id: str | None = None
    if guild_type in ("RELIGIOUS_ORDER", "KNIGHTLY_ORDER"):
        deity_id = hq.dominant_faith_id or "LIGHT"

    g = GuildOrganization(
        id=gid,
        guild_type=guild_type,
        name=name,
        founding_year=world.year,
        leader_name=leader_name,
        leader_race=hq.race,
        leader_age=rng.randint(26, 46),
        members_count=rng.randint(35, 75),
        reputation=spec.base_reputation,
        resources=spec.base_resources,
        headquarters_settlement_id=hq.id,
        territory_settlement_ids={hq.id},
        deity_id=deity_id,
        active=True,
    )
    _record_guild_history(
        g,
        world.year,
        "FOUNDED",
        f"Founded in {hq.name} ({hq.race}) under Grandmaster {leader_name} ({spec.domain_focus}).",
    )
    world.guilds[gid] = g

    if emit is not None:
        emit(
            "GUILD_FOUNDED",
            7,
            f"INDEPENDENT INSTITUTION FOUNDED: {g.name} ({spec.label}) opened its headquarters in {hq.name} "
            f"under {leader_name}, operating beyond royal borders!",
            [],
            hq.id,
        )
    return g


def initialize_guilds(world: World, rng: random.Random) -> None:
    """Seed 4 foundational supra-kingdom institutions at Year 0 (remaining 4 emerge organically)."""
    world.guilds.clear()
    starters = ("MERCHANT_GUILD", "ADVENTURERS_GUILD", "DRUID_CIRCLE", "RELIGIOUS_ORDER")
    for gtype in starters:
        hq = _pick_hq_for_type(world, gtype, rng)
        if hq is not None:
            found_guild(world, gtype, hq, rng, emit=None)


def _sync_inter_guild_diplomacy(world: World, rng: random.Random, emit: EmitFn) -> None:
    """Establish natural Guild Alliances and erupt rival Guild Wars across the continent."""
    active = sorted((g for g in world.guilds.values() if g.active), key=lambda x: x.id)
    if len(active) < 2:
        return

    for i in range(len(active)):
        ga = active[i]
        sa = GUILD_CATALOG[ga.guild_type]
        for j in range(i + 1, len(active)):
            gb = active[j]
            # Form natural alliance
            if (
                gb.guild_type in sa.natural_allies
                and gb.id not in ga.allied_guild_ids
                and gb.id not in ga.rival_guild_ids
                and rng.random() < 0.04
            ):
                ga.allied_guild_ids.add(gb.id)
                gb.allied_guild_ids.add(ga.id)
                _record_guild_history(ga, world.year, "ALLIANCE", f"Forged cross-border pact with {gb.name}.")
                _record_guild_history(gb, world.year, "ALLIANCE", f"Forged cross-border pact with {ga.name}.")
                emit(
                    "GUILD_ALLIANCE",
                    6,
                    f"GUILD ALLIANCE: {ga.name} and {gb.name} signed a supra-kingdom mutual accord across "
                    f"{len(ga.territory_settlement_ids | gb.territory_settlement_ids)} cities.",
                    [],
                    ga.headquarters_settlement_id,
                )
            # Trigger rivalry / Guild War
            elif gb.guild_type in sa.natural_rivals:
                shared = ga.territory_settlement_ids & gb.territory_settlement_ids
                if shared and rng.random() < 0.025:
                    ga.rival_guild_ids.add(gb.id)
                    gb.rival_guild_ids.add(ga.id)
                    ga.allied_guild_ids.discard(gb.id)
                    gb.allied_guild_ids.discard(ga.id)
                    a_wins = (ga.resources + ga.members_count * 2 + rng.uniform(-80, 80)) >= (
                        gb.resources + gb.members_count * 2
                    )
                    winner, loser = (ga, gb) if a_wins else (gb, ga)
                    loot = round(min(loser.resources * 0.22, 110.0), 1)
                    loser.resources = round(max(30.0, loser.resources - loot), 1)
                    winner.resources = round(winner.resources + loot, 1)
                    loser.members_count = max(15, int(loser.members_count * 0.86))
                    site_id = sorted(shared)[0]
                    site = world.settlements.get(site_id)
                    site_name = site.name if site else "the borderlands"
                    _record_guild_history(
                        winner,
                        world.year,
                        "GUILD_WAR",
                        f"Defeated rival {loser.name} in a Guild War across {site_name} (+{int(loot)} resources).",
                    )
                    _record_guild_history(
                        loser,
                        world.year,
                        "GUILD_WAR",
                        f"Suffered defeat in a Guild War against {winner.name} in {site_name} (-{int(loot)} resources).",
                    )
                    emit(
                        "GUILD_WAR",
                        7,
                        f"GUILD WAR: {winner.name} crushed rival {loser.name} in shadow-street clashes across "
                        f"{site_name}, seizing {int(loot)} wealth and institutional clout!",
                        [],
                        site_id,
                    )
                    return


def _execute_guild_action(
    world: World,
    g: GuildOrganization,
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
) -> None:
    """Execute one domain-specific supra-kingdom action for an active Guild/Institution."""
    chapters = [
        world.settlements[sid]
        for sid in sorted(g.territory_settlement_ids)
        if sid in world.settlements and world.settlements[sid].alive
    ]
    if not chapters:
        return

    gtype = g.guild_type
    if gtype == "MERCHANT_GUILD":
        # Economic leverage surpassing small kingdoms — AND crisis profiteering during Trade Supply Shocks!
        active_routes = sum(1 for r in world.trade_routes.values() if r.status == "ACTIVE")
        g.resources = round(min(2500.0, g.resources + 18.0 + active_routes * 5.0), 1)
        shocked_chapters = [c for c in chapters if c.trade_shock_years > 0 or c.trade_unrest >= 35.0]
        if shocked_chapters and rng.random() < 0.35:
            target = max(shocked_chapters, key=lambda st: (st.trade_shock_years, st.trade_unrest))
            fac = world.factions.get(target.faction_id)
            g.actions_count += 1
            g.resources = round(min(2500.0, g.resources + 75.0), 1)
            g.reputation = round(clamp(g.reputation + 2.0, -100.0, 100.0), 1)
            # Offers emergency escort & credit in exchange for political & tariff concessions!
            target.food = min(max(450.0, target.population * 3.0), target.food + target.population * 0.28)
            target.trade_unrest = round(max(0.0, target.trade_unrest - 10.0), 1)
            _record_guild_history(
                g,
                world.year,
                "CRISIS_LEVERAGE",
                f"Provided emergency caravan escorts to crisis-hit {target.name} in exchange for political concessions (+75 clout).",
            )
            emit(
                "GUILD_LEVERAGE",
                8,
                f"CRISIS CONCESSIONS: Exploiting the supply crisis in {target.name}, {g.name} offered armed caravan "
                f"protection and credit to {fac.name if fac else target.name} in exchange for sweeping political concessions "
                f"(Guild Clout {int(g.resources)})!",
                [target.ruler_id] if target.ruler_id else [],
                target.id,
            )
        elif g.resources >= 340.0 and rng.random() < 0.08:
            target = rng.choice(chapters)
            fac = world.factions.get(target.faction_id)
            fac_pop = sum(s.population for s in world.faction_settlements(target.faction_id)) if fac else 9999
            g.actions_count += 1
            if fac and fac_pop < 3500 and target.trade_unrest < 30.0:
                target.trade_unrest = round(min(100.0, target.trade_unrest + 24.0), 1)
                g.reputation = round(clamp(g.reputation - 4.0, -100.0, 100.0), 1)
                _record_guild_history(
                    g,
                    world.year,
                    "LEVERAGE",
                    f"Outspent and pressured {fac.name} in {target.name} via trade tariffs (Treasury {int(g.resources)}).",
                )
                emit(
                    "GUILD_LEVERAGE",
                    7,
                    f"MERCHANT SUPREMACY: Outweighing {fac.name}'s treasury (Clout {int(g.resources)}), "
                    f"{g.name} forced trade concessions in {target.name} through an economic squeeze!",
                    [target.ruler_id] if target.ruler_id else [],
                    target.id,
                )
            else:
                target.food = min(max(450.0, target.population * 3.0), target.food + target.population * 0.45)
                target.trade_unrest = round(max(0.0, target.trade_unrest - 18.0), 1)
                g.reputation = round(clamp(g.reputation + 4.0, -100.0, 100.0), 1)

    elif gtype == "MAGES_GUILD":
        g.resources = round(min(1600.0, g.resources + 14.0), 1)
        # Defy a king's anti-magic / zealous policy in a chapter city!
        if rng.random() < 0.065:
            target = max(chapters, key=lambda st: (st.zealotry, st.arcane_level))
            ruler = world.characters.get(target.ruler_id) if target.ruler_id else None
            if ruler and ruler.alive and (target.zealotry >= 15.0 or ruler.trait("curiosity") < 0.48 or rng.random() < 0.35):
                g.actions_count += 1
                target.arcane_level = round(min(10.0, target.arcane_level + 0.45), 2)
                target.zealotry = round(max(0.0, target.zealotry - 16.0), 1)
                _record_guild_history(
                    g,
                    world.year,
                    "DEFIANCE",
                    f"Openly defied {ruler.name} of House {ruler.house} in {target.name}, protecting arcane freedom.",
                )
                emit(
                    "GUILD_DEFIANCE",
                    8,
                    f"MAGES DEFY THE CROWN: {g.name} rejected the royal edicts of {ruler.name} (House {ruler.house}) "
                    f"in {target.name}, asserting supra-kingdom arcane autonomy!",
                    [ruler.id],
                    target.id,
                )

    elif gtype == "ASSASSIN_BROTHERHOOD":
        g.resources = round(min(1500.0, g.resources + 12.0), 1)
        # Political assassination to topple and replace a mortal ruler!
        if rng.random() < 0.028:
            victims = [
                (st, world.characters.get(st.ruler_id))
                for st in chapters
                if st.ruler_id is not None
            ]
            valid = [
                (st, r) for st, r in victims
                if r is not None and r.alive and not r.is_lich and not r.is_chosen
            ]
            if valid:
                target, ruler = rng.choice(valid)
                assert ruler is not None
                g.actions_count += 1
                g.resources = round(g.resources + 65.0, 1)
                g.reputation = round(clamp(g.reputation - 8.0, -100.0, 100.0), 1)
                kill_char_fn(ruler, f"politically assassinated by {g.name}")
                _record_guild_history(
                    g,
                    world.year,
                    "ASSASSINATION",
                    f"Assassinated ruler {ruler.name} of House {ruler.house} in {target.name}, reshaping royal succession.",
                )
                emit(
                    "GUILD_ASSASSINATION",
                    9,
                    f"POLITICAL REGICIDE: Agents of {g.name} infiltrated the citadel of {target.name} and "
                    f"assassinated {ruler.name} of House {ruler.house}, plunging the throne into succession!",
                    [ruler.id],
                    target.id,
                )

    elif gtype == "THIEVES_GUILD":
        siphoned = round(14.0 + len(chapters) * 6.0, 1)
        g.resources = round(min(1800.0, g.resources + siphoned), 1)
        if rng.random() < 0.05:
            target = rng.choice(chapters)
            target.trade_unrest = round(min(100.0, target.trade_unrest + 12.0), 1)
            g.actions_count += 1

    elif gtype == "KNIGHTLY_ORDER":
        g.resources = round(min(1600.0, g.resources + 12.0), 1)
        # Strike active Abyssal Rifts or purge Apocalyptic Cults!
        cult_town = next((st for st in chapters if st.is_apocalyptic_cult), None)
        if cult_town is not None:
            g.actions_count += 1
            purge_apocalyptic_cult(world, cult_town, g.name, g.deity_id or "LIGHT", emit)
            g.reputation = round(clamp(g.reputation + 8.0, -100.0, 100.0), 1)
            _record_guild_history(g, world.year, "CRUSADE", f"Purged an Apocalyptic Cult in {cult_town.name}.")
        else:
            active_rifts = [r for r in world.abyssal_rifts.values() if r.active]
            if active_rifts and rng.random() < 0.18:
                rift = active_rifts[0]
                rift.strength = max(10.0, rift.strength - rng.uniform(45.0, 90.0))
                g.actions_count += 1
                g.reputation = round(clamp(g.reputation + 5.0, -100.0, 100.0), 1)

    elif gtype == "DRUID_CIRCLE":
        g.resources = round(min(1200.0, g.resources + 10.0), 1)
        # Restore regional ecology & protect apex fauna
        for st in chapters[:2]:
            ez = get_eco_zone(world, st.x, st.y, st.biome)
            if ez is not None:
                ez.resource_abundance = round(min(100.0, ez.resource_abundance + 5.5), 1)
                for sp, val in list(ez.apex_populations.items()):
                    if sp not in world.extinct_species and 0.0 < val < 35.0:
                        ez.apex_populations[sp] = round(min(60.0, val + 6.0), 1)
        g.actions_count += 1

    elif gtype == "RELIGIOUS_ORDER":
        g.resources = round(min(1500.0, g.resources + 12.0), 1)
        for st in chapters:
            if st.is_apocalyptic_cult and rng.random() < 0.25:
                purge_apocalyptic_cult(world, st, g.name, g.deity_id or "LIGHT", emit)
                g.actions_count += 1
                _record_guild_history(g, world.year, "PURGE", f"Cleansed cultists in {st.name}.")
            elif not st.is_apocalyptic_cult:
                st.faith_devotion = round(min(1.0, st.faith_devotion + 0.04), 3)
                st.faith_level = round(min(100.0, st.faith_level + 4.0), 1)

    elif gtype == "ADVENTURERS_GUILD":
        g.resources = round(min(1500.0, g.resources + 14.0), 1)
        # Train & sponsor active Adventuring Parties
        for p in world.adventuring_parties.values():
            if p.active and rng.random() < 0.15:
                for cid in p.member_ids:
                    ch = world.characters.get(cid)
                    if ch and ch.alive and ch.level < 18:
                        ch.level = min(20, ch.level + 1)
                        ensure_subclass(world, ch)
                g.actions_count += 1
                g.reputation = round(clamp(g.reputation + 2.0, -100.0, 100.0), 1)
                break


def update_guilds_5y(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
) -> None:
    """5-year lifecycle tick for all 8 independent Guilds & Institutions."""
    if world.year % 5 != 0:
        return
    living = world.living_settlements()
    if not living:
        return
    living_ids = {s.id for s in living}

    # 1. Organically found missing guild archetypes up to MAX_ACTIVE_GUILDS
    active_guilds = [g for g in world.guilds.values() if g.active]
    active_types = {g.guild_type for g in active_guilds}
    if len(active_guilds) < MAX_ACTIVE_GUILDS:
        missing = [gt for gt in ALL_GUILD_TYPES if gt not in active_types]
        if missing and rng.random() < 0.14:
            gtype = rng.choice(missing)
            hq = _pick_hq_for_type(world, gtype, rng)
            if hq is not None:
                found_guild(world, gtype, hq, rng, emit=emit)

    # 2. Update each active guild (leader succession, chapter territory spread across kingdoms, actions)
    for g in sorted((x for x in world.guilds.values() if x.active), key=lambda x: x.id):
        g.territory_settlement_ids &= living_ids
        if not g.territory_settlement_ids:
            # Relocate HQ if still wealthy, otherwise dissolve
            if g.resources >= 140.0 and living:
                new_hq = _pick_hq_for_type(world, g.guild_type, rng)
                if new_hq:
                    g.headquarters_settlement_id = new_hq.id
                    g.territory_settlement_ids.add(new_hq.id)
                    g.resources = round(g.resources * 0.6, 1)
                    _record_guild_history(g, world.year, "RELOCATED", f"Rebuilt headquarters in {new_hq.name}.")
                    continue
            g.active = False
            g.dissolved_year = world.year
            _record_guild_history(g, world.year, "DISSOLVED", "Collapsed after losing its last chapter hall.")
            continue

        if g.headquarters_settlement_id not in living_ids:
            g.headquarters_settlement_id = sorted(g.territory_settlement_ids)[0]

        # Leader aging & succession
        g.leader_age += 5
        if g.leader_age >= 72 and rng.random() < 0.35:
            hq = world.settlements.get(g.headquarters_settlement_id)
            new_race = hq.race if hq else g.leader_race
            old_leader = g.leader_name
            g.leader_name = f"{rng.choice(_LEADER_NAMES)} ({new_race})"
            g.leader_race = new_race
            g.leader_age = rng.randint(25, 42)
            _record_guild_history(
                g, world.year, "SUCCESSION", f"{g.leader_name} succeeded {old_leader} as Grandmaster."
            )

        # Expand chapter halls across kingdom borders (up to 6 chapters)
        if len(g.territory_settlement_ids) < 6 and g.resources >= 140.0 and rng.random() < 0.12:
            candidates = [s for s in living if s.id not in g.territory_settlement_ids]
            if candidates:
                # Favor opening in a different faction than HQ for authentic supra-kingdom reach!
                hq = world.settlements.get(g.headquarters_settlement_id)
                foreign = [s for s in candidates if hq is None or s.faction_id != hq.faction_id]
                new_ch = rng.choice(foreign if foreign else candidates)
                g.territory_settlement_ids.add(new_ch.id)
                g.members_count = min(600, g.members_count + rng.randint(15, 35))
                if len(g.territory_settlement_ids) in (3, 5):
                    _record_guild_history(
                        g,
                        world.year,
                        "EXPANSION",
                        f"Opened chapter hall in {new_ch.name} ({new_ch.race}), spanning {len(g.territory_settlement_ids)} cities.",
                    )

        # Grow membership softly
        g.members_count = min(650, max(20, g.members_count + rng.randint(-2, 6)))
        _execute_guild_action(world, g, rng, emit, kill_char_fn)

    # 3. Inter-guild alliances & Guild Wars
    _sync_inter_guild_diplomacy(world, rng, emit)


# ------------------------------------------------------------------
# Fast O(<=10) Mechanical Bonus & Serialization Helpers
# ------------------------------------------------------------------
def get_settlement_guild_food_bonus(world: World, settlement_id: int) -> float:
    guilds = world.guilds
    if not guilds:
        return 0.0
    wd = world.__dict__
    cached: list[GuildOrganization] | None = wd.get("_active_food_guilds")
    if cached is not None and wd.get("_active_food_guilds_len", -1) == len(guilds):
        live = [g for g in cached if g.active]
        if len(live) != len(cached):
            wd["_active_food_guilds"] = live
    else:
        live = [
            g
            for g in guilds.values()
            if g.active and g.guild_type in ("MERCHANT_GUILD", "DRUID_CIRCLE")
        ]
        wd["_active_food_guilds"] = live
        wd["_active_food_guilds_len"] = len(guilds)
    if not live:
        return 0.0
    bonus = 0.0
    for g in live:
        if settlement_id in g.territory_settlement_ids:
            bonus += 0.06 if g.guild_type == "MERCHANT_GUILD" else 0.05
    return round(min(0.14, bonus), 3) if bonus > 0.0 else 0.0


def get_faction_guild_military_bonus(world: World, faction_id: int) -> float:
    if not world.guilds:
        return 0.0
    fac_town_ids = {s.id for s in world.faction_settlements(faction_id)}
    if not fac_town_ids:
        return 0.0
    bonus = 0.0
    for g in world.guilds.values():
        if not g.active or not (g.territory_settlement_ids & fac_town_ids):
            continue
        if g.guild_type == "KNIGHTLY_ORDER":
            bonus += 0.12
        elif g.guild_type == "ADVENTURERS_GUILD":
            bonus += 0.05
    return round(min(0.20, bonus), 3)


def serialize_settlement_guilds(world: World, settlement_id: int) -> list[dict[str, object]]:
    if not world.guilds:
        return []
    out: list[dict[str, object]] = []
    for g in sorted(world.guilds.values(), key=lambda x: x.id):
        if g.active and settlement_id in g.territory_settlement_ids:
            spec = GUILD_CATALOG[g.guild_type]
            out.append(
                {
                    "id": g.id,
                    "name": g.name,
                    "guildType": g.guild_type,
                    "label": spec.label,
                    "isHq": g.headquarters_settlement_id == settlement_id,
                }
            )
    return out
