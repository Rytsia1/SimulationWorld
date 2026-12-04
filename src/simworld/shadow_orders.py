"""Landless Shadow Factions operating behind the scenes: Silver Harpers, Black Network, Emerald Enclave & Cult of the Wyrm."""

from __future__ import annotations

import random
from typing import Callable

from simworld.celestials import liberate_infernal_vassal
from simworld.diplomacy import get_or_create_relation
from simworld.dnd_classes import get_class_spec
from simworld.models import Biome, Character, Settlement, ShadowOrder, World
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]
KillCharFn = Callable[[Character, str], None]
RecomputeStatsFn = Callable[[Settlement], None]

ORDER_DEFINITIONS: tuple[tuple[str, str, str, str], ...] = (
    ("silver_harpers", "The Silver Harpers", "Silver Harpers", "Covert balance, archive rescue & anti-tyranny"),
    ("black_network", "The Black Network (Zhentarim)", "Black Network", "Shadow mercenaries, smuggling & sabotage"),
    ("emerald_enclave", "The Emerald Enclave", "Emerald Enclave", "Wilderness preservation & anti-overhunting"),
    ("cult_of_the_wyrm", "The Cult of the Wyrm", "Cult of the Wyrm", "Forbidden arcana, Lichdom & draconic zealotry"),
)


def initialize_shadow_orders(world: World, rng: random.Random) -> None:
    """Create the 4 landless Shadow Orders and plant their initial covert Shadow Cells."""
    world.shadow_orders.clear()
    world.zhentarim_mercenaries.clear()
    living = sorted(world.living_settlements(), key=lambda s: s.id)

    for oid, name, short_label, agenda in ORDER_DEFINITIONS:
        order = ShadowOrder(
            id=oid,
            name=name,
            short_label=short_label,
            agenda=agenda,
            influence=round(rng.uniform(44.0, 58.0), 1),
        )
        if living:
            picks = _rank_infiltration_targets(world, order, living, rng)[: min(2, len(living))]
            for s in picks:
                order.cell_settlement_ids.add(s.id)
        world.shadow_orders[oid] = order


def get_settlement_shadow_cells(world: World, settlement_id: int) -> list[str]:
    """Return short labels of active Shadow Orders maintaining a covert cell in settlement_id."""
    if not world.shadow_orders:
        return []
    return [
        order.short_label
        for order in world.shadow_orders.values()
        if settlement_id in order.cell_settlement_ids
    ]


def get_zhentarim_mercenary_bonus(world: World, faction_id: int) -> float:
    """Return active Black Network (Zhentarim) mercenary combat multiplier (+0.32) if contracted."""
    until = world.zhentarim_mercenaries.get(faction_id, 0)
    return 0.32 if world.year <= until else 0.0


def harper_rescue_archive_tech(
    world: World,
    origin: Settlement,
    stripped_techs: list[str],
    rng: random.Random,
    emit: EmitFn,
    recompute_stats_fn: RecomputeStatsFn,
) -> list[str]:
    """
    Reactive Silver Harpers hook: when an archive burns, nearby Harper agents may smuggle
    endangered scrolls to another Harper cell before the technology vanishes from history.
    """
    if not stripped_techs:
        return []
    harpers = world.shadow_orders.get("silver_harpers")
    if harpers is None:
        return []

    has_cell = origin.id in harpers.cell_settlement_ids
    if not has_cell and harpers.influence < 55.0:
        return []

    rescue_prob = 0.42 if has_cell else 0.16
    if rng.random() > rescue_prob:
        return []

    safe_cells = [
        s
        for sid in sorted(harpers.cell_settlement_ids)
        if sid != origin.id and (s := world.settlements.get(sid)) is not None and s.alive
    ]
    if not safe_cells:
        return []

    recipient = rng.choice(safe_cells)
    rescued: list[str] = []
    for tid in stripped_techs:
        if tid not in recipient.known_techs:
            recipient.known_techs.add(tid)
            rescued.append(tid)
            break  # Smuggle one endangered manuscript per rescue

    if not rescued:
        return []

    recompute_stats_fn(recipient)
    harpers.ops_executed += 1
    harpers.influence = round(min(100.0, harpers.influence + 3.5), 1)
    tech_label = rescued[0].replace("_", " ").title()
    emit(
        "HARPER_RESCUE",
        7,
        f"HARPER LORE RESCUE: As flames consumed {origin.name}, agents of The Silver Harpers smuggled "
        f"scrolls of {tech_label} to their hidden cell in {recipient.name}, preserving it from oblivion!",
        [recipient.ruler_id] if recipient.ruler_id else [],
        recipient.id,
    )
    return rescued


def _rank_infiltration_targets(
    world: World,
    order: ShadowOrder,
    candidates: list[Settlement],
    rng: random.Random,
) -> list[Settlement]:
    """Score candidate settlements based on each Shadow Order's strategic agenda."""
    scored: list[tuple[float, Settlement]] = []
    for s in candidates:
        score = rng.uniform(0.0, 1.2)
        ruler = world.characters.get(s.ruler_id) if s.ruler_id else None
        if order.id == "silver_harpers":
            if s.has_archive:
                score += 1.6
            if s.has_infernal_pact or s.is_necropolis:
                score += 1.8
            if ruler and ruler.trait("empathy") >= 0.65:
                score += 0.9
        elif order.id == "black_network":
            if s.biome == Biome.COASTAL:
                score += 1.5
            if s.population >= 400:
                score += 1.2
            if ruler and ruler.trait("cunning") >= 0.60:
                score += 0.9
        elif order.id == "emerald_enclave":
            if s.biome in (Biome.FOREST, Biome.TUNDRA, Biome.PLAINS):
                score += 1.8
            if s.subrace_id in ("wood_elf", "stout_halfling", "lightfoot_halfling"):
                score += 1.1
        elif order.id == "cult_of_the_wyrm":
            if s.biome == Biome.VOLCANIC or s.is_danger_zone:
                score += 1.7
            if s.tech_level >= 5.0 or s.magic_dependency >= 0.45:
                score += 1.3
            if ruler and ruler.trait("ambition") >= 0.68:
                score += 1.2
        scored.append((score, s))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [s for _, s in scored]


def _step_harpers_op(world: World, order: ShadowOrder, rng: random.Random, emit: EmitFn) -> bool:
    """Silver Harpers undermine tyrants, Infernal vassals, and Necropolises, or rally underdog alliances."""
    living = world.living_settlements()
    # Priority 1: Undermine an Infernal Pact vassal or Lich Necropolis
    dark_targets = [
        s for s in living if s.has_infernal_pact or s.is_necropolis
    ]
    if dark_targets and rng.random() < 0.65:
        target = rng.choice(dark_targets)
        fac = world.factions.get(target.faction_id)
        if target.has_infernal_pact and fac and rng.random() < 0.45:
            if liberate_infernal_vassal(world, fac, "covert agents of The Silver Harpers", emit):
                order.ops_executed += 1
                order.last_major_op_year = world.year
                order.influence = round(min(100.0, order.influence + 6.0), 1)
                return True
        if target.is_necropolis:
            target.undead_ratio = round(max(0.0, target.undead_ratio - 0.14), 4)
            if target.undead_ratio < 0.50:
                target.is_necropolis = False
            order.ops_executed += 1
            order.last_major_op_year = world.year
            order.influence = round(min(100.0, order.influence + 5.0), 1)
            emit(
                "HARPER_SABOTAGE",
                8,
                f"HARPER RESISTANCE: Covert Silver Harper agents smuggled radiant wards into the Necropolis of "
                f"{target.name}, disrupting its necromantic rituals and weakening undead control!",
                [target.ruler_id] if target.ruler_id else [],
                target.id,
            )
            return True

    # Priority 2: Balance of power — secretly broker friendship between two mortal factions facing a hegemon
    factions = sorted(world.living_factions(), key=lambda f: f.id)
    if len(factions) >= 3:
        towns_cnt = {f.id: len(world.faction_settlements(f.id)) for f in factions}
        hegemon = max(factions, key=lambda f: towns_cnt[f.id])
        if towns_cnt[hegemon.id] >= 4:
            underdogs = [f for f in factions if f.id != hegemon.id and not f.has_infernal_pact]
            if len(underdogs) >= 2:
                fa, fb = rng.sample(underdogs, 2)
                rel = get_or_create_relation(world, fa.id, fb.id)
                rel.score = round(clamp(rel.score + 24.0, -100.0, 100.0), 2)
                order.ops_executed += 1
                order.last_major_op_year = world.year
                order.influence = round(min(100.0, order.influence + 4.0), 1)
                emit(
                    "HARPER_SABOTAGE",
                    7,
                    f"HARPER DIPLOMACY: Operating from the shadows, The Silver Harpers united {fa.name} and "
                    f"{fb.name} (+24 standing) as a covert counterweight to the dominant {hegemon.name}.",
                    [cid for cid in (fa.ruler_id, fb.ruler_id) if cid is not None],
                    fa.capital_settlement_id,
                )
                return True
    return False


def _step_black_network_op(
    world: World,
    order: ShadowOrder,
    rng: random.Random,
    emit: EmitFn,
    recompute_stats_fn: RecomputeStatsFn,
) -> bool:
    """Black Network (Zhentarim) hires out mercenary armies to swing wars or sabotages rival walls."""
    active_wars = [w for w in world.wars.values() if w.active]
    if active_wars and rng.random() < 0.65:
        war = rng.choice(active_wars)
        # Offer Zhentarim mercenaries to the underdog belligerent
        atk_pop = sum(s.population for s in world.faction_settlements(war.attacker_faction_id))
        def_pop = sum(s.population for s in world.faction_settlements(war.defender_faction_id))
        client_id = war.attacker_faction_id if atk_pop <= def_pop else war.defender_faction_id
        client = world.factions.get(client_id)
        if client and client.alive and world.year > world.zhentarim_mercenaries.get(client_id, 0):
            world.zhentarim_mercenaries[client_id] = world.year + 10
            order.ops_executed += 1
            order.last_major_op_year = world.year
            order.influence = round(min(100.0, order.influence + 5.5), 1)
            emit(
                "ZHENTARIM_MERCENARIES",
                8,
                f"BLACK NETWORK CONTRACT: The Black Network (Zhentarim) dispatched elite shadow mercenaries "
                f"to bolster {client.name} (+32% military power for 10 years) in exchange for trade concessions!",
                [client.ruler_id] if client.ruler_id else [],
                client.capital_settlement_id,
            )
            return True

    # Otherwise: sabotage fortifications of a rival fortified city while skimming black-market stores
    fortified = [
        s for s in world.living_settlements()
        if s.fortification >= 0.35 and s.id in order.cell_settlement_ids
    ]
    if fortified:
        target = rng.choice(fortified)
        target.fortification = round(max(0.0, target.fortification - 0.32), 3)
        recompute_stats_fn(target)
        order.ops_executed += 1
        order.last_major_op_year = world.year
        order.influence = round(min(100.0, order.influence + 3.5), 1)
        emit(
            "ZHENTARIM_SABOTAGE",
            7,
            f"BLACK NETWORK SABOTAGE: Smugglers of The Black Network bribed gate captains in {target.name}, "
            f"crippling its fortifications and siphoning black-market tribute.",
            [target.ruler_id] if target.ruler_id else [],
            target.id,
        )
        return True
    return False


def _step_emerald_enclave_op(
    world: World,
    order: ShadowOrder,
    rng: random.Random,
    emit: EmitFn,
) -> bool:
    """Emerald Enclave sabotages overhunting & restores endangered apex species or depleted biome flora."""
    if not world.eco_zones:
        return False

    # Priority 1: Rescue an endangered non-extinct apex species (0 < pop_index <= 28)
    endangered: list[tuple[float, str, str]] = []
    for zid, zone in world.eco_zones.items():
        for sp, val in zone.apex_populations.items():
            if sp not in world.extinct_species and 0.0 < val <= 28.0:
                endangered.append((val, zid, sp))

    if endangered:
        endangered.sort(key=lambda item: item[0])
        _, zid, sp = endangered[0]
        zone = world.eco_zones[zid]
        zone.apex_populations[sp] = round(min(100.0, zone.apex_populations[sp] + 26.0), 1)
        zone.resource_abundance = round(min(100.0, zone.resource_abundance + 18.0), 1)

        # Disrupt nearest high-tech hunting settlement in that sector
        near_towns = [
            s for s in world.living_settlements()
            if (s.x - zone.center_x) ** 2 + (s.y - zone.center_y) ** 2 <= 400.0
        ]
        target_s = max(near_towns, key=lambda s: s.tech_level) if near_towns else None
        if target_s is not None:
            target_s.food = round(target_s.food * 0.88, 1)

        order.ops_executed += 1
        order.last_major_op_year = world.year
        order.influence = round(min(100.0, order.influence + 5.5), 1)
        town_note = f" by sabotaging hunting guilds around {target_s.name}" if target_s else ""
        emit(
            "ENCLAVE_INTERVENTION",
            8,
            f"EMERALD ENCLAVE SANCTUARY: Rangers of The Emerald Enclave intervened in {zid.replace('_', ' ')}"
            f"{town_note}, pulling {sp} back from the brink of extinction ({int(zone.apex_populations[sp])}/100)!",
            [target_s.ruler_id] if (target_s and target_s.ruler_id) else [],
            target_s.id if target_s else None,
        )
        return True

    # Priority 2: Replant severely depleted flora (e.g., burned Duskwood or Firelichen)
    depleted = [z for z in world.eco_zones.values() if z.resource_abundance <= 38.0]
    if depleted:
        zone = min(depleted, key=lambda z: z.resource_abundance)
        zone.resource_abundance = round(min(100.0, zone.resource_abundance + 28.0), 1)
        order.ops_executed += 1
        order.last_major_op_year = world.year
        order.influence = round(min(100.0, order.influence + 4.0), 1)
        emit(
            "ENCLAVE_INTERVENTION",
            7,
            f"EMERALD ENCLAVE REGROWTH: Druids of The Emerald Enclave secretly tended scarred groves in "
            f"{zone.id.replace('_', ' ')}, restoring flora abundance to {int(zone.resource_abundance)}/100.",
            [],
            None,
        )
        return True
    return False


def _step_cult_of_the_wyrm_op(
    world: World,
    order: ShadowOrder,
    rng: random.Random,
    emit: EmitFn,
    recompute_stats_fn: RecomputeStatsFn,
) -> bool:
    """Cult of the Wyrm whispers forbidden rituals to ambitious rulers, destabilizes The Weave, or rouses Dragons."""
    cell_towns = [
        s
        for sid in sorted(order.cell_settlement_ids)
        if (s := world.settlements.get(sid)) is not None and s.alive and s.ruler_id is not None
    ]
    ambitious_hosts = [
        (s, r)
        for s in cell_towns
        if (r := world.characters.get(s.ruler_id)) is not None
        and r.alive
        and not r.is_chosen
        and r.trait("ambition") >= 0.64
    ]

    if ambitious_hosts and rng.random() < 0.72:
        target_s, ruler = rng.choice(ambitious_hosts)
        ruler.traits["ambition"] = round(min(0.98, ruler.trait("ambition") + 0.08), 3)
        ruler.traits["cunning"] = round(min(0.98, ruler.trait("cunning") + 0.07), 3)
        ruler.traits["empathy"] = round(max(0.05, ruler.trait("empathy") - 0.07), 3)
        target_s.relics += 4
        recompute_stats_fn(target_s)
        world.weave_stability = round(max(0.0, world.weave_stability - 10.0), 1)

        order.ops_executed += 1
        order.last_major_op_year = world.year
        order.influence = round(min(100.0, order.influence + 5.5), 1)
        emit(
            "CULT_WHISPER",
            8,
            f"CULT OF THE WYRM WHISPERS: Secret emissaries of The Cult of the Wyrm gifted forbidden draconic "
            f"tomes to {ruler.name} of House {ruler.house} in {target_s.name}, fueling dark ambition and "
            f"straining The Weave ({int(world.weave_stability)}/100)!",
            [ruler.id],
            target_s.id,
        )
        return True

    # Alternate: stir wild True Dragons in Volcanic Eco-Zones (if not extinct!)
    if "True Dragons" not in world.extinct_species and world.eco_zones:
        volc_zones = [z for z in world.eco_zones.values() if z.biome == Biome.VOLCANIC]
        if volc_zones:
            vz = rng.choice(volc_zones)
            vz.apex_populations["True Dragons"] = round(
                min(100.0, vz.apex_populations.get("True Dragons", 40.0) + 18.0), 1
            )
            world.dragon_population = min(155, world.dragon_population + 14)
            order.ops_executed += 1
            order.last_major_op_year = world.year
            order.influence = round(min(100.0, order.influence + 4.5), 1)
            emit(
                "CULT_WHISPER",
                8,
                f"WYRM AWAKENING: Zealots of The Cult of the Wyrm performed dark offerings in "
                f"{vz.id.replace('_', ' ')}, rousing wild True Dragons across the volcanic peaks!",
                [],
                None,
            )
            return True
    return False


def update_shadow_orders(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    recompute_stats_fn: RecomputeStatsFn,
) -> None:
    """
    Every 5 years: maintain covert Shadow Cells across living cities, run ruler counter-espionage
    purges, and execute behind-the-scenes operations for all 4 landless Shadow Orders.
    """
    if world.year % 5 != 0 or not world.shadow_orders:
        return

    living = sorted(world.living_settlements(), key=lambda s: s.id)
    if not living:
        return
    living_ids = {s.id for s in living}

    # 1. Cell pruning, resilient covert infiltration, and ruler counter-espionage purges
    for oid in sorted(world.shadow_orders.keys()):
        order = world.shadow_orders[oid]
        order.cell_settlement_ids &= living_ids

        # Natural influence drift toward 50 (ebbs and flows across millennia)
        order.influence = round(clamp(order.influence + (50.0 - order.influence) * 0.04 + rng.uniform(-1.5, 1.5), 10.0, 100.0), 1)

        # Resilient covert recruitment: maintain 2..5 strategic cells so landless orders never go extinct
        target_cells = 3 if order.influence < 65.0 else 5
        if len(order.cell_settlement_ids) < target_cells:
            unoccupied = [s for s in living if s.id not in order.cell_settlement_ids]
            if unoccupied and (len(order.cell_settlement_ids) < 2 or rng.random() < 0.40):
                ranked = _rank_infiltration_targets(world, order, unoccupied, rng)
                if ranked:
                    order.cell_settlement_ids.add(ranked[0].id)

        # Counter-espionage: cunning rulers can uncover and purge a Shadow Cell in their city!
        for sid in sorted(order.cell_settlement_ids):
            s = world.settlements.get(sid)
            if not s or not s.alive or s.ruler_id is None:
                continue
            ruler = world.characters.get(s.ruler_id)
            if not ruler or not ruler.alive or ruler.trait("cunning") < 0.78:
                continue
            esp_mult = 1.0 + get_class_spec(ruler.dnd_class).espionage_bonus
            purge_chance = clamp((ruler.trait("cunning") - 0.72) * 0.14 * esp_mult, 0.01, 0.075)
            if rng.random() < purge_chance:
                order.cell_settlement_ids.discard(sid)
                order.cells_purged += 1
                order.influence = round(max(10.0, order.influence - 9.0), 1)
                emit(
                    "SHADOW_CELL_PURGED",
                    7,
                    f"SHADOW CELL PURGED: Sharp-eyed spies under {ruler.name} of House {ruler.house} uncovered "
                    f"and dismantled a hidden {order.short_label} cell inside {s.name}!",
                    [ruler.id],
                    s.id,
                )
                break

        # 2. Execute each order's signature behind-the-scenes operation (rate-limited ~every 35-60y per order)
        if world.year - order.last_major_op_year < 35:
            continue
        op_chance = clamp(0.14 + (order.influence - 40.0) * 0.004, 0.08, 0.36)
        if rng.random() > op_chance:
            continue

        if oid == "silver_harpers":
            _step_harpers_op(world, order, rng, emit)
        elif oid == "black_network":
            _step_black_network_op(world, order, rng, emit, recompute_stats_fn)
        elif oid == "emerald_enclave":
            _step_emerald_enclave_op(world, order, rng, emit)
        elif oid == "cult_of_the_wyrm":
            _step_cult_of_the_wyrm_op(world, order, rng, emit, recompute_stats_fn)
