"""Multi-year Coalition Warfare, Battles, Sieges, City Sacking, and Peace Treaties."""

from __future__ import annotations

import math
import random
from typing import Callable

from simworld.artifacts import (
    get_faction_artifact_military_bonus,
    loot_artifacts_on_city_sack,
)
from simworld.celestials import liberate_infernal_vassal
from simworld.diplomacy import get_or_create_relation, rel_key
from simworld.abilities import ability_mod, class_bonus, is_arcane
from simworld.ambitions import get_commander_psychology_modifier
from simworld.corsairs import get_faction_mercenary_military_bonus
from simworld.wonders import (
    get_faction_wonder_military_bonus,
    get_faction_wonder_target_sids,
    get_settlement_wonder_sabotage_resistance,
    get_wonder_race_rivals,
    handle_wonder_on_city_sack,
)
from simworld.ecology import (
    deplete_zone_flora_from_disaster,
    get_faction_domestication_military_bonus,
    trigger_fleshwart_bloom,
)
from simworld.guilds import get_faction_guild_military_bonus
from simworld.knowledge import burn_archive_and_check_loss, recompute_settlement_derived_stats
from simworld.lichdom import (
    destroy_lich_permanently,
    handle_lich_battle_slaying,
    is_faction_lich_ruled,
)
from simworld.magic import get_faction_arcane_military_bonus
from simworld.maritime import can_reach
from simworld.models import (
    Character,
    DiplomacyStatus,
    Faction,
    Settlement,
    War,
    World,
)
from simworld.pantheon import (
    convert_city_on_conquest,
    get_faction_faith_military_bonus,
    get_settlement_domain_modifier,
)
from simworld.races import get_race_spec
from simworld.shadow_orders import get_zhentarim_mercenary_bonus
from simworld.trade import get_faction_trade_military_bonus
from simworld.urban import damage_buildings_on_sack, get_faction_urban_military_bonus
from simworld.weave import is_in_dead_magic_zone, is_spellplague_active
from simworld.worldgen import clamp, spawn_character

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]
KillCharFn = Callable[[Character, str], None]
RegisterCharFn = Callable[[Character], None]
DestroySettlementFn = Callable[[Settlement, str, int], None]


def _side_military_strength(
    world: World,
    leader_id: int,
    ally_ids: set[int],
    rng: random.Random,
) -> tuple[float, int, Character | None, list[Settlement]]:
    """Compute effective military strength, mobilized troops, commander, and side settlements."""
    leader = world.factions.get(leader_id)
    commander = world.characters.get(leader.ruler_id) if (leader and leader.ruler_id) else None
    leader_towns = world.faction_settlements(leader_id)
    ally_towns: list[Settlement] = []
    for aid in sorted(ally_ids):
        ally_towns.extend(world.faction_settlements(aid))

    all_towns = leader_towns + ally_towns
    if not all_towns:
        return 0.0, 0, commander, []

    total_strength = 0.0
    mobilized = 0
    plague_now = is_spellplague_active(world)
    for s in all_towns:
        mob_rate = 0.18 if s.faction_id == leader_id else 0.10
        troops = max(12, int(s.population * mob_rate))
        mobilized += troops
        magic_dead = plague_now or is_in_dead_magic_zone(world, s.x, s.y)
        tech_mult = 1.0 + 0.10 * s.tech_level
        if "ironworking" in s.known_techs:
            tech_mult += 0.18
        if "gunpowder" in s.known_techs:
            tech_mult += 0.30
        if not magic_dead:
            if "alchemical_fire" in s.known_techs:
                tech_mult += 0.15
            if "runic_metallurgy" in s.known_techs:
                tech_mult += 0.25
            if world.year <= s.arcane_golden_age_until:
                tech_mult += 0.35
        if get_race_spec(s.subrace_id).has_trait("military_ferocity"):
            tech_mult += 0.25
        if s.undead_ratio > 0.0:
            tech_mult += (-0.20 if magic_dead else 0.25) * s.undead_ratio
        dragon_mult = (1.25 if magic_dead else 1.75) if world.settlement_is_dragon_shielded(s) else 1.0
        total_strength += troops * tech_mult * dragon_mult

    # Infernal Pact temporary 15-year military surge
    if leader and leader.has_infernal_pact:
        has_surge = any(
            p.active and p.faction_id == leader_id and world.year <= p.military_boost_until
            for p in world.infernal_pacts.values()
        )
        if has_surge:
            total_strength *= 1.60

    # Permanent Faction domesticated mounts & war-beasts (e.g., Griffon Cavalry, Dragon Riding)
    dom_bonus = get_faction_domestication_military_bonus(leader)
    if dom_bonus > 0.0:
        total_strength *= 1.0 + dom_bonus

    # Temporary Black Network (Zhentarim) shadow mercenary contract (+32% strength)
    zhent_bonus = get_zhentarim_mercenary_bonus(world, leader_id)
    if zhent_bonus > 0.0:
        total_strength *= 1.0 + zhent_bonus

    # Independent Free Mercenary Companies hired during wartime (+18%..+30% strength)
    if world.mercenary_companies:
        merc_bonus = get_faction_mercenary_military_bonus(world, leader_id)
        if merc_bonus > 0.0:
            total_strength *= 1.0 + merc_bonus

    # Great Wonders permanent military bonus
    if world.great_wonders:
        w_mil = get_faction_wonder_military_bonus(world, leader_id, vs_fiend=False)
        if w_mil > 0.0:
            total_strength *= 1.0 + w_mil

    # Supernatural Afflictions combat bonus (Night Court levies +16%, Lycanthrope commander +22%)
    if world.vampire_covens or world.lycan_packs or world.lycans_cursed_total > 0:
        from simworld.afflictions import get_faction_affliction_military_bonus

        aff_mil = get_faction_affliction_military_bonus(world, leader_id)
        if aff_mil > 0.0:
            total_strength *= 1.0 + aff_mil

    # Held Legendary Artifacts & Strategic Trade Route military bonuses (Deep Steel / Firelichen)
    art_mil = get_faction_artifact_military_bonus(world, leader_id, vs_fiend_or_undead=False)
    if art_mil > 0.0:
        total_strength *= 1.0 + art_mil
    trade_mil = get_faction_trade_military_bonus(world, leader_id)
    if trade_mil > 0.0:
        total_strength *= 1.0 + trade_mil
    faith_mil = get_faction_faith_military_bonus(world, leader_id, vs_fiend=False)
    if faith_mil > 0.0:
        total_strength *= 1.0 + faith_mil
    arc_mil = get_faction_arcane_military_bonus(world, leader_id)
    if arc_mil > 0.0:
        total_strength *= 1.0 + arc_mil
    guild_mil = get_faction_guild_military_bonus(world, leader_id)
    if guild_mil > 0.0:
        total_strength *= 1.0 + guild_mil
    urban_mil = get_faction_urban_military_bonus(world, leader_id)
    if urban_mil > 0.0:
        total_strength *= 1.0 + urban_mil
    from simworld.civilizations import get_faction_specialization_military_bonus

    spec_mil = get_faction_specialization_military_bonus(world, leader_id)
    if spec_mil > 0.0:
        total_strength *= 1.0 + spec_mil
    from simworld.politics import (
        get_faction_political_mobilization_bonus,
        get_faction_political_warfare_bonus,
    )

    pol_mil = get_faction_political_warfare_bonus(world, leader_id) + get_faction_political_mobilization_bonus(world, leader_id)
    if pol_mil != 0.0:
        total_strength *= max(0.85, 1.0 + pol_mil)
    if world.ancient_civilizations:
        from simworld.ancients import get_faction_ancient_military_bonus

        anc_mil = get_faction_ancient_military_bonus(world, leader_id)
        if anc_mil > 0.0:
            total_strength *= 1.0 + anc_mil
    if world.cultures and leader is not None:
        cap = world.settlements.get(leader.capital_settlement_id)
        if cap and cap.alive and cap.culture_id:
            from simworld.cultures import get_settlement_culture_modifiers

            cul_mil = get_settlement_culture_modifiers(world, cap)["military_bonus"]
            if cul_mil > 0.0:
                total_strength *= 1.0 + cul_mil

    # Commander traits, psychology & D&D class martial/arcane bonus modify tactical effectiveness
    courage = commander.trait("courage") if (commander and commander.alive) else 0.5
    cunning = commander.trait("cunning") if (commander and commander.alive) else 0.5
    cls_mil = 0.0
    psych_mil = get_commander_psychology_modifier(commander)
    if commander and commander.alive:
        cls_mil = class_bonus(commander, "military") * (0.25 if (is_arcane(commander) and plague_now) else 1.0)
        cls_mil += 0.03 * max(ability_mod(commander, "STR"), ability_mod(commander, "DEX")) + 0.02 * ability_mod(commander, "CON")
    tactical_mult = (0.85 + 0.28 * courage + 0.24 * cunning + cls_mil + psych_mil) * rng.uniform(0.82, 1.18)
    return total_strength * tactical_mult, mobilized, commander, leader_towns


def declare_war(
    world: World,
    attacker: Faction,
    defender: Faction,
    casus_belli: str,
    rng: random.Random,
    emit: EmitFn,
) -> War:
    """Create a War object, pull strong allies (ALLIED, score >= 50) into coalitions, and emit WAR_DECLARED."""
    rel = get_or_create_relation(world, attacker.id, defender.id)
    rel.status = DiplomacyStatus.AT_WAR
    rel.score = clamp(rel.score - 25.0, -100.0, 100.0)
    rel.grudge += 15.0

    war = War(
        id=world.allocate_war_id(),
        attacker_faction_id=attacker.id,
        defender_faction_id=defender.id,
        start_year=world.year,
        casus_belli=casus_belli,
    )

    # Coalition Call-to-Arms: allies with relation >= +50 join the war
    living_factions = sorted(world.living_factions(), key=lambda f: f.id)
    for other in living_factions:
        if other.id in (attacker.id, defender.id):
            continue
        r_atk = get_or_create_relation(world, other.id, attacker.id)
        r_def = get_or_create_relation(world, other.id, defender.id)
        if r_def.status == DiplomacyStatus.ALLIED and r_def.score >= 50.0 and r_atk.status != DiplomacyStatus.ALLIED:
            if r_atk.status != DiplomacyStatus.TRUCE:
                war.defender_allies.add(other.id)
                r_atk.status = DiplomacyStatus.AT_WAR
        elif r_atk.status == DiplomacyStatus.ALLIED and r_atk.score >= 50.0 and r_def.status != DiplomacyStatus.ALLIED:
            if r_def.status != DiplomacyStatus.TRUCE:
                war.attacker_allies.add(other.id)
                r_def.status = DiplomacyStatus.AT_WAR

    world.wars[war.id] = war

    cb_label = casus_belli.replace("_", " ")
    ally_note = ""
    if war.attacker_allies or war.defender_allies:
        ally_note = f" Coalition allies joined ({len(war.attacker_allies)} with attacker, {len(war.defender_allies)} with defender)."
    emit(
        "WAR_DECLARED",
        7,
        f"WAR DECLARED: {attacker.name} (House {attacker.ruling_house}) declared war on {defender.name} "
        f"(House {defender.ruling_house}) over {cb_label}.{ally_note}",
        [cid for cid in (attacker.ruler_id, defender.ruler_id) if cid is not None],
        attacker.capital_settlement_id,
    )
    if world.multilateral_treaties:
        from simworld.councils import check_war_declaration_treaty_violation

        check_war_declaration_treaty_violation(world, attacker.id, defender.id, casus_belli, emit)
    return war


def step_war_declarations(world: World, rng: random.Random, emit: EmitFn) -> None:
    """Evaluate Utility Scoring for ambitious Faction leaders to declare war when relation < -40."""
    active_wars = [w for w in world.wars.values() if w.active]
    if len(active_wars) >= 3:
        return

    busy_factions: set[int] = set()
    for w in active_wars:
        busy_factions.add(w.attacker_faction_id)
        busy_factions.add(w.defender_faction_id)

    factions = sorted(world.living_factions(), key=lambda f: f.id)
    if len(factions) < 2:
        return

    towns_by_fid: dict[int, list[Settlement]] = {}
    for s in world.living_settlements():
        towns_by_fid.setdefault(s.faction_id, []).append(s)
    pop_by_fid: dict[int, int] = {}
    tech_by_fid: dict[int, float] = {}
    for f in factions:
        ft = towns_by_fid.get(f.id, ())
        pop_by_fid[f.id] = sum(s.population for s in ft)
        tech_by_fid[f.id] = (sum(s.tech_level for s in ft) / len(ft)) if ft else 1.0

    for atk in factions:
        if atk.id in busy_factions or len(active_wars) >= 3:
            continue
        ruler = world.characters.get(atk.ruler_id) if atk.ruler_id else None
        if not ruler or not ruler.alive:
            continue
        atk_pop = pop_by_fid[atk.id]
        if atk_pop < 160:
            continue
        atk_tech = tech_by_fid[atk.id]
        atk_power = atk_pop * (1.0 + 0.15 * atk_tech)
        atk_bonded = atk.ruling_house in world.dragonbond_houses
        atk_spec = get_race_spec(atk.subrace_id)
        race_war_mod = 0.0
        if atk_spec.has_trait("peaceful_nature"):
            race_war_mod -= 0.55
        if atk_spec.has_trait("chromatic_expansion"):
            race_war_mod += 0.22
        if atk_spec.has_trait("military_ferocity"):
            race_war_mod += 0.25
        base_ruler_util = (
            0.75 * ruler.trait("ambition")
            + 0.35 * ruler.trait("courage")
            - 0.50 * ruler.trait("empathy")
            - 0.45 * ruler.trait("caution")
            + race_war_mod
        )

        best_target: Faction | None = None
        best_utility = 0.0
        best_cb = "territorial_conquest"

        for dfn in factions:
            if dfn.id == atk.id or dfn.id in busy_factions:
                continue
            if atk.race != "Demon" and dfn.race != "Demon" and not can_reach(world, atk.id, dfn.id):
                continue
            rel = get_or_create_relation(world, atk.id, dfn.id)
            if rel.status != DiplomacyStatus.NEUTRAL or rel.score > -40.0:
                continue

            dfn_pop = max(1, pop_by_fid[dfn.id])
            dfn_tech = tech_by_fid[dfn.id]

            power_adv = atk_power / (dfn_pop * (1.0 + 0.15 * dfn_tech))
            if atk_bonded and dfn.ruling_house not in world.dragonbond_houses:
                power_adv *= 1.65

            hostility = (-rel.score - 40.0) / 60.0
            wonder_targets = get_faction_wonder_target_sids(world, dfn.id) if world.great_wonders else set()
            race_rivals = get_wonder_race_rivals(world, atk.id) if world.great_wonders else set()
            is_wonder_rival = dfn.id in race_rivals
            wonder_pull = (0.35 if is_wonder_rival else 0.0) + (0.22 if wonder_targets else 0.0)
            utility = (
                base_ruler_util
                + 0.45 * clamp(power_adv - 0.85, -0.5, 1.4)
                + 0.45 * hostility
                + wonder_pull
            )
            if utility > best_utility:
                best_utility = utility
                best_target = dfn
                if is_wonder_rival:
                    best_cb = "wonder_rivalry"
                elif wonder_targets and ruler.trait("ambition") >= 0.58:
                    best_cb = "wonder_plunder"
                elif rel.grudge >= 15.0:
                    best_cb = "ancient_grudge"
                elif atk.ruling_house in world.dragonbond_houses and dfn.ruling_house not in world.dragonbond_houses:
                    best_cb = "dragon_supremacy"
                elif atk.ideology != dfn.ideology:
                    best_cb = "ideological_schism"
                else:
                    best_cb = "territorial_conquest"

        if best_target is not None and best_utility >= 0.78 and rng.random() < clamp((best_utility - 0.65) * 0.28, 0.04, 0.30):
            war = declare_war(world, atk, best_target, best_cb, rng, emit)
            active_wars.append(war)
            busy_factions.add(atk.id)
            busy_factions.add(best_target.id)


def _pick_frontier_target(
    attacker_towns: list[Settlement],
    defender_towns: list[Settlement],
    wonder_target_sids: set[int] | None = None,
) -> Settlement:
    if not attacker_towns:
        if wonder_target_sids:
            for d in defender_towns:
                if d.id in wonder_target_sids:
                    return d
        return defender_towns[0]
    ax = sum(s.x for s in attacker_towns) / len(attacker_towns)
    ay = sum(s.y for s in attacker_towns) / len(attacker_towns)
    if wonder_target_sids:
        return min(
            defender_towns,
            key=lambda d: math.hypot(d.x - ax, d.y - ay) * (0.45 if d.id in wonder_target_sids else 1.0),
        )
    return min(defender_towns, key=lambda d: math.hypot(d.x - ax, d.y - ay))


def _conclude_war(
    world: World,
    war: War,
    outcome: str,
    emit: EmitFn,
    truce_years: int = 20,
) -> None:
    war.active = False
    war.end_year = world.year
    war.outcome = outcome

    atk_side = {war.attacker_faction_id} | war.attacker_allies
    def_side = {war.defender_faction_id} | war.defender_allies

    # Transition bilateral relations from AT_WAR -> TRUCE (only if no other active war links them)
    other_war_pairs: set[tuple[int, int]] = set()
    for ow in world.wars.values():
        if ow.active and ow.id != war.id:
            for a in ({ow.attacker_faction_id} | ow.attacker_allies):
                for b in ({ow.defender_faction_id} | ow.defender_allies):
                    other_war_pairs.add(rel_key(a, b))

    for a in atk_side:
        for b in def_side:
            if a == b or rel_key(a, b) in other_war_pairs:
                continue
            rel = get_or_create_relation(world, a, b)
            if rel.status == DiplomacyStatus.AT_WAR:
                rel.status = DiplomacyStatus.TRUCE
                rel.truce_until_year = world.year + truce_years

    fa = world.factions.get(war.attacker_faction_id)
    fb = world.factions.get(war.defender_faction_id)
    duration = max(1, world.year - war.start_year)
    emit(
        "PEACE_TREATY",
        7,
        f"PEACE TREATY: The {duration}-year war between {fa.name if fa else 'Attacker'} and "
        f"{fb.name if fb else 'Defender'} ended ({outcome}; {war.casualties:,} total casualties). "
        f"A {truce_years}-year truce was sworn.",
        [cid for cid in (fa.ruler_id if fa else None, fb.ruler_id if fb else None) if cid is not None],
        fa.capital_settlement_id if fa else None,
    )


def _active_wars(world: World) -> list[War]:
    wdict = world.wars
    if not wdict:
        return []
    cached: list[War] | None = world.__dict__.get("_active_wars_list")
    seen: int = world.__dict__.get("_active_wars_len", -1)
    if cached is None or seen != len(wdict):
        live = [w for w in wdict.values() if w.active]
        world.__dict__["_active_wars_list"] = live
        world.__dict__["_active_wars_len"] = len(wdict)
        return live
    live = [w for w in cached if w.active]
    if len(live) != len(cached):
        world.__dict__["_active_wars_list"] = live
    return live


def step_war_resolution(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
    register_char_fn: RegisterCharFn,
    destroy_settlement_fn: DestroySettlementFn,
) -> None:
    """Resolve yearly battles, sieges, city sacking (with Archive Destruction), and peace treaties."""
    active_wars = sorted(_active_wars(world), key=lambda w: w.id)
    for war in active_wars:
        fa = world.factions.get(war.attacker_faction_id)
        fb = world.factions.get(war.defender_faction_id)
        if not fa or not fb or not fa.alive or not fb.alive:
            _conclude_war(world, war, "total collapse of belligerent", emit)
            continue

        atk_str, atk_mob, atk_cmd, atk_towns = _side_military_strength(
            world, war.attacker_faction_id, war.attacker_allies, rng
        )
        def_str, def_mob, def_cmd, def_towns = _side_military_strength(
            world, war.defender_faction_id, war.defender_allies, rng
        )
        if not atk_towns or not def_towns:
            _conclude_war(world, war, "territorial exhaustion", emit)
            continue

        # Mortal Chosen & radiant Legendary Artifacts receive anti-fiend & anti-undead bonuses!
        fa_lich = is_faction_lich_ruled(world, fa)
        fb_lich = is_faction_lich_ruled(world, fb)
        if fb.has_infernal_pact or fb_lich:
            if atk_cmd and atk_cmd.alive and atk_cmd.is_chosen:
                atk_str *= 1.48
            atk_af = get_faction_artifact_military_bonus(world, fa.id, vs_fiend_or_undead=True) - get_faction_artifact_military_bonus(world, fa.id, vs_fiend_or_undead=False)
            if atk_af > 0.0:
                atk_str *= 1.0 + atk_af
            atk_faf = get_faction_faith_military_bonus(world, fa.id, vs_fiend=True) - get_faction_faith_military_bonus(world, fa.id, vs_fiend=False)
            if atk_faf > 0.0:
                atk_str *= 1.0 + atk_faf
            if world.great_wonders:
                atk_waf = get_faction_wonder_military_bonus(world, fa.id, vs_fiend=True) - get_faction_wonder_military_bonus(world, fa.id, vs_fiend=False)
                if atk_waf > 0.0:
                    atk_str *= 1.0 + atk_waf
        if fa.has_infernal_pact or fa_lich:
            if def_cmd and def_cmd.alive and def_cmd.is_chosen:
                def_str *= 1.48
            def_af = get_faction_artifact_military_bonus(world, fb.id, vs_fiend_or_undead=True) - get_faction_artifact_military_bonus(world, fb.id, vs_fiend_or_undead=False)
            if def_af > 0.0:
                def_str *= 1.0 + def_af
            def_faf = get_faction_faith_military_bonus(world, fb.id, vs_fiend=True) - get_faction_faith_military_bonus(world, fb.id, vs_fiend=False)
            if def_faf > 0.0:
                def_str *= 1.0 + def_faf
            if world.great_wonders:
                def_waf = get_faction_wonder_military_bonus(world, fb.id, vs_fiend=True) - get_faction_wonder_military_bonus(world, fb.id, vs_fiend=False)
                if def_waf > 0.0:
                    def_str *= 1.0 + def_waf

        # World Council Coalition Crusade & Rogue State Enforcement bonuses (+15%)
        if world.multilateral_treaties:
            from simworld.councils import get_faction_council_military_bonus

            atk_cb = get_faction_council_military_bonus(
                world, fa.id, fb.id, vs_lich=fb_lich, vs_fiend=fb.has_infernal_pact
            )
            if atk_cb > 0.0:
                atk_str *= 1.0 + atk_cb
            def_cb = get_faction_council_military_bonus(
                world, fb.id, fa.id, vs_lich=fa_lich, vs_fiend=fa.has_infernal_pact
            )
            if def_cb > 0.0:
                def_str *= 1.0 + def_cb

        war.battles_fought += 1
        # Determine who holds the initiative this campaign year
        atk_leads = atk_str >= def_str
        winner_faction = fa if atk_leads else fb
        loser_faction = fb if atk_leads else fa
        win_cmd = atk_cmd if atk_leads else def_cmd
        lose_cmd = def_cmd if atk_leads else atk_cmd
        win_towns = atk_towns if atk_leads else def_towns
        lose_towns = def_towns if atk_leads else atk_towns
        win_str = atk_str if atk_leads else def_str
        lose_str = def_str if atk_leads else atk_str

        wonder_sids = get_faction_wonder_target_sids(world, loser_faction.id) if world.great_wonders else None
        target_city = _pick_frontier_target(win_towns, lose_towns, wonder_sids)
        win_courage = win_cmd.trait("courage") if (win_cmd and win_cmd.alive) else 0.5
        win_cunning = win_cmd.trait("cunning") if (win_cmd and win_cmd.alive) else 0.5

        # Siege power vs. city defense_level (cunning & Dark Elf siege_sabotage bypass walls!)
        has_siege_tech = any("siege_engineering" in s.known_techs for s in win_towns)
        has_gunpowder = any("gunpowder" in s.known_techs for s in win_towns)
        has_sabotage = get_race_spec(winner_faction.subrace_id).has_trait("siege_sabotage")
        trick_sab = get_settlement_domain_modifier(world, win_towns[0], "sabotage_bonus") if win_towns else 0.0
        sabotage_bonus = (0.25 if has_sabotage else 0.0) + trick_sab
        wonder_sab_res = get_settlement_wonder_sabotage_resistance(world, target_city.id) if world.great_wonders else 0.0
        gate_betrayal = (win_cunning >= 0.64 or has_sabotage) and rng.random() < (
            (0.18 + 0.24 * max(0.0, win_cunning - 0.45) + sabotage_bonus) * (1.0 - wonder_sab_res)
        )

        # Increment border conflict heat (feeds Half-Orc emergence!)
        target_city.conflict_heat += 1

        effective_defense = target_city.defense_level * (0.50 if gate_betrayal else 1.0)
        siege_attack_power = (
            win_str
            * (1.25 if has_siege_tech else 1.0)
            * (1.22 if has_gunpowder else 1.0)
            * (1.0 + 0.18 * win_courage)
        )
        siege_defense_power = lose_str * (1.0 + 0.14 * effective_defense)

        # Compute battle casualties
        win_loss_frac = clamp(0.05 + 0.05 * win_courage * (lose_str / max(win_str, 1.0)), 0.03, 0.16)
        lose_loss_frac = clamp(0.11 + 0.10 * (win_str / max(lose_str, 1.0)), 0.06, 0.26)
        win_cas = max(8, int((atk_mob if atk_leads else def_mob) * win_loss_frac))
        lose_cas = max(12, int(target_city.population * lose_loss_frac))

        # Apply losses to target city and largest winning town
        lead_win_town = max(win_towns, key=lambda s: s.population)
        lead_win_town.population = max(25, lead_win_town.population - win_cas)
        target_city.population = max(15, target_city.population - lose_cas)
        war.casualties += win_cas + lose_cas

        # Raise the Fallen: Lich-ruled realms raise battlefield dead into their Necropolis ranks!
        if not is_spellplague_active(world):
            if is_faction_lich_ruled(world, winner_faction) and lead_win_town.undead_ratio > 0.0:
                raised = int((win_cas + lose_cas) * 0.28 * lead_win_town.undead_ratio)
                lead_win_town.population += raised
            elif is_faction_lich_ruled(world, loser_faction) and target_city.undead_ratio > 0.0:
                raised = int((win_cas + lose_cas) * 0.16 * target_city.undead_ratio)
                target_city.population += raised

        # Risk of losing a commander in fierce fighting (Liches reform via Phylactery!)
        cmd_slain: Character | None = None
        if lose_cmd and lose_cmd.alive and lose_cmd.settlement_id == target_city.id and rng.random() < 0.16:
            if lose_cmd.is_lich:
                reformed = handle_lich_battle_slaying(
                    world, lose_cmd, f"forces of {winner_faction.name}", rng, emit, kill_char_fn
                )
                if not reformed:
                    cmd_slain = lose_cmd
            else:
                kill_char_fn(lose_cmd, f"slain in battle against the {winner_faction.name}")
                cmd_slain = lose_cmd
        elif win_cmd and win_cmd.alive and win_courage > 0.72 and rng.random() < 0.09:
            if win_cmd.is_lich:
                reformed = handle_lich_battle_slaying(
                    world, win_cmd, f"defenders of {target_city.name}", rng, emit, kill_char_fn
                )
                if not reformed:
                    cmd_slain = win_cmd
            else:
                kill_char_fn(win_cmd, f"slain leading a frontal charge at {target_city.name}")
                cmd_slain = win_cmd

        # Emit MAJOR_BATTLE if bloody or commander slain
        if (win_cas + lose_cas) >= 160 or cmd_slain is not None:
            tactic = (
                "an ambush and gate betrayal"
                if gate_betrayal
                else ("a ferocious frontal assault" if win_courage >= 0.65 else "a grinding siege")
            )
            slain_note = f" Commander {cmd_slain.name} (House {cmd_slain.house}) fell in combat." if cmd_slain else ""
            emit(
                "MAJOR_BATTLE",
                8,
                f"MAJOR BATTLE outside {target_city.name}: {winner_faction.name} defeated {loser_faction.name} "
                f"via {tactic} ({win_cas + lose_cas:,} casualties).{slain_note}",
                [cid for cid in (win_cmd.id if win_cmd else None, lose_cmd.id if lose_cmd else None) if cid],
                target_city.id,
            )
            trigger_fleshwart_bloom(world, target_city)
            if (win_cas + lose_cas) >= 1000:
                from simworld.landmarks import apply_extreme_terrain_mutation

                apply_extreme_terrain_mutation(
                    world,
                    "BONEFIELD",
                    target_city.x,
                    target_city.y,
                    f"A catastrophic battle outside {target_city.name} between {winner_faction.name} and "
                    f"{loser_faction.name} left {win_cas + lose_cas:,} fallen across the earth.",
                    rng,
                    emit,
                    settlement_name=target_city.name,
                    casualties=win_cas + lose_cas,
                    actor_ids=[cid for cid in (win_cmd.id if win_cmd else None, lose_cmd.id if lose_cmd else None) if cid],
                    settlement_id=target_city.id,
                )

        # Check Siege Breach -> CITY_SACKED + Archive Destruction check!
        city_fell = siege_attack_power > siege_defense_power * 1.18 and rng.random() < (0.48 if gate_betrayal else 0.36)
        if city_fell:
            target_city.fortification = round(max(0.0, target_city.fortification - 0.45), 3)
            deplete_zone_flora_from_disaster(world, target_city, amount=14.0)
            loot = target_city.food * 0.35
            target_city.food = max(0.0, target_city.food - loot)
            lead_win_town.food += loot
            recompute_settlement_derived_stats(target_city)

            breach_text = "after a treacherous gate betrayal" if gate_betrayal else "after breaching its walls"
            emit(
                "CITY_SACKED",
                9,
                f"CITY SACKED: Forces of {winner_faction.name} stormed {target_city.name} {breach_text}, "
                f"seizing the city from {loser_faction.name}!",
                [cid for cid in (win_cmd.id if win_cmd else None, target_city.ruler_id) if cid],
                target_city.id,
            )
            if target_city.urban_tier == "City":
                from simworld.landmarks import apply_extreme_terrain_mutation

                apply_extreme_terrain_mutation(
                    world,
                    "BONEFIELD",
                    target_city.x,
                    target_city.y,
                    f"The brutal sack of the great city of {target_city.name} by {winner_faction.name} "
                    f"scarred the surrounding approaches with ash and graves.",
                    rng,
                    emit,
                    settlement_name=target_city.name,
                    casualties=win_cas + lose_cas,
                    actor_ids=[cid for cid in (win_cmd.id if win_cmd else None, target_city.ruler_id) if cid],
                    settlement_id=target_city.id,
                )
            if win_cmd and win_cmd.alive and win_cmd.is_chosen and loser_faction.has_infernal_pact:
                liberate_infernal_vassal(
                    world,
                    loser_faction,
                    f"Mortal Chosen {win_cmd.name} of House {win_cmd.house}",
                    emit,
                    [win_cmd.id],
                )

            # Loot any Legendary Artifacts stored in the sacked city's vault & check conquest faith conversion / cult purge!
            loot_artifacts_on_city_sack(world, target_city, winner_faction, lead_win_town, win_cmd, emit)
            convert_city_on_conquest(world, target_city, winner_faction, rng, emit)
            damage_buildings_on_sack(world, target_city, f"the sack by {winner_faction.name}", rng, emit)
            if world.great_wonders:
                handle_wonder_on_city_sack(world, target_city, winner_faction, win_cmd, rng, emit)
            if target_city.population >= 30:
                from simworld.festivals import register_memorial_tradition

                register_memorial_tradition(world, target_city, f"the Sack by {winner_faction.name}")
            if target_city.population >= 60:
                from simworld.migrations import trigger_crisis_refugees

                trigger_crisis_refugees(
                    world,
                    target_city,
                    "WAR",
                    f"the sack by {winner_faction.name}",
                    0.18,
                    rng,
                    emit,
                )

            # Archive destruction & global tech regression check!
            burn_archive_and_check_loss(
                world,
                target_city,
                cause=f"the sack of {target_city.name} by {winner_faction.name}",
                rng=rng,
                emit=emit,
                severity=0.76,
                actor_ids=[cid for cid in (win_cmd.id if win_cmd else None, target_city.ruler_id) if cid],
            )

            if target_city.population < 25:
                destroy_settlement_fn(target_city, f"the sack by {winner_faction.name}", 9)
            else:
                # Transfer conquered settlement to winner Faction & install a governor (usually winner's House)
                old_ruler = world.characters.get(target_city.ruler_id) if target_city.ruler_id else None
                if old_ruler and old_ruler.alive and old_ruler.is_lich and old_ruler.phylactery_settlement_id == target_city.id:
                    destroy_lich_permanently(
                        world,
                        old_ruler,
                        slayer_label=f"the coalition sack of {target_city.name} by {winner_faction.name}",
                        cause=f"Phylactery smashed during the sack of {target_city.name} by {winner_faction.name}",
                        emit=emit,
                        kill_char_fn=kill_char_fn,
                        actor_ids=[win_cmd.id] if win_cmd else [],
                    )
                elif old_ruler and old_ruler.alive and rng.random() < 0.65:
                    kill_char_fn(old_ruler, f"executed during the sack of {target_city.name}")

                target_city.conflict_heat += 2
                target_city.faction_id = winner_faction.id
                if win_cmd and rng.random() < 0.72:
                    gov_spec = get_race_spec(winner_faction.subrace_id)
                    gov_age = max(20, int(gov_spec.lifespan_min * rng.uniform(0.26, 0.40)))
                    gov = spawn_character(
                        world,
                        house=winner_faction.ruling_house,
                        subrace_id=winner_faction.subrace_id,
                        age=gov_age,
                        parent_id=win_cmd.id,
                        settlement_id=target_city.id,
                        role="RULER",
                        rng=rng,
                        parent_traits=win_cmd.traits,
                    )
                    win_cmd.children_count += 1
                    register_char_fn(gov)
                    target_city.ruler_id = gov.id

            # End war if defender lost its last city or suffered decisive sack
            remaining_def = world.faction_settlements(loser_faction.id)
            if not remaining_def:
                _conclude_war(world, war, f"decisive victory by {winner_faction.name}", emit)
                continue
            if len(remaining_def) <= 1 and rng.random() < 0.60:
                _conclude_war(world, war, f"fall of {target_city.name}", emit)
                continue

        # Exhaustion / negotiated peace check
        duration = world.year - war.start_year
        total_atk_pop = sum(s.population for s in atk_towns)
        total_def_pop = sum(s.population for s in def_towns)
        if (
            duration >= 9
            or min(total_atk_pop, total_def_pop) < 110
            or (duration >= 4 and rng.random() < 0.22)
        ):
            _conclude_war(world, war, "negotiated peace after war exhaustion", emit)
