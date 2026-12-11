"""World-Driven Quest Generation System: Stateful Quest Board (OPEN -> CLAIMED -> COMPLETED / EXPIRED) & TPK Escalation."""

from __future__ import annotations

import math
import random
from typing import Callable

from simworld.diplomacy import get_or_create_relation
from simworld.models import AdventuringParty, Biome, Quest, Settlement, World

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]

MAX_OPEN_QUESTS = 12


def _nearest_living_settlement(world: World, x: float, y: float) -> Settlement | None:
    living = world.living_settlements()
    if not living:
        return None
    return min(living, key=lambda s: (s.x - x) ** 2 + (s.y - y) ** 2)


def _condition_still_valid(world: World, q: Quest) -> bool:
    """Verify whether the underlying world state that generated a quest still exists."""
    qt = q.quest_type
    tid = q.target_id
    if qt == "SEAL_ABYSSAL_RIFT" and isinstance(tid, int):
        r = world.abyssal_rifts.get(tid)
        return bool(r and r.active)
    if qt == "HUNT_THE_BEAST" and isinstance(tid, str) and ":" in tid:
        zid, sp = tid.split(":", 1)
        z = world.eco_zones.get(zid)
        return bool(z and sp not in world.extinct_species and z.apex_populations.get(sp, 0.0) >= 40.0)
    if qt == "RECOVER_LOST_KNOWLEDGE" and isinstance(tid, int):
        reg = world.regions.get(tid)
        return bool(reg and (reg.buried_techs & world.lost_techs))
    if qt in ("NOBLE_RESCUE", "NOBLE_ASSASSINATION") and isinstance(tid, int):
        w = world.wars.get(tid)
        return bool(w and w.active)
    if qt == "FREE_THE_ENSLAVED" and isinstance(tid, int):
        fac = world.factions.get(tid)
        return bool(fac and fac.alive and fac.has_infernal_pact)
    if qt == "HUNT_LICH_PHYLACTERY" and isinstance(tid, int):
        st = world.settlements.get(tid)
        r = world.characters.get(st.ruler_id) if (st and st.ruler_id) else None
        return bool(st and st.alive and r and r.alive and r.is_lich)
    if qt == "HUNT_VAMPIRE_COVEN" and isinstance(tid, int):
        cv = world.vampire_covens.get(tid)
        return bool(cv and cv.status == "NIGHT_COURT")
    if qt == "HUNT_LYCAN_ALPHA" and isinstance(tid, int):
        pk = world.lycan_packs.get(tid)
        return bool(pk and pk.status in ("ROAMING", "HOLD_RULED"))
    if qt == "PURGE_SHADOW_CELL" and isinstance(tid, str) and ":" in tid:
        oid, sid_str = tid.split(":", 1)
        order = world.shadow_orders.get(oid)
        return bool(order and int(sid_str) in order.cell_settlement_ids)
    if qt == "PROTECT_TRADE_ROUTE":
        if isinstance(tid, str) and tid.startswith("zone:"):
            z = world.eco_zones.get(tid[5:])
            return bool(z and world.year <= z.trade_blocked_until)
        if isinstance(tid, int):
            st = world.settlements.get(tid)
            return bool(st and st.alive)
    return True


def _apply_expiration_consequence(world: World, q: Quest, emit: EmitFn) -> None:
    """Apply a light, authentic world consequence when a real threat quest goes unanswered too long."""
    qt = q.quest_type
    sponsor = world.settlements.get(q.sponsor_settlement_id) if q.sponsor_settlement_id else None
    note = ""

    if qt == "HUNT_THE_BEAST" and sponsor and sponsor.alive:
        loss = max(6, int(sponsor.population * 0.03))
        sponsor.population = max(25, sponsor.population - loss)
        note = f"The unchecked beast mauled frontier farms near {sponsor.name} (-{loss} lives)."
    elif qt == "PROTECT_TRADE_ROUTE" and sponsor and sponsor.alive:
        sponsor.food = round(sponsor.food * 0.86, 1)
        note = f"Bandits and raiders strangled caravans into {sponsor.name} (-14% stores)."
    elif qt in ("NOBLE_RESCUE", "NOBLE_ASSASSINATION") and isinstance(q.target_id, int):
        w = world.wars.get(q.target_id)
        if w and w.active:
            rel = get_or_create_relation(world, w.attacker_faction_id, w.defender_faction_id)
            rel.grudge = round(rel.grudge + 10.0, 2)
            note = "Bitter noble vendettas deepened (+10 grudge)."
    elif qt == "FREE_THE_ENSLAVED" and isinstance(q.target_id, int):
        for st in world.faction_settlements(q.target_id):
            st.population = max(25, int(st.population * 0.96))
        note = "The Infernal Soul Tax tightened its grip on captive mortals."

    if note and q.urgency >= 7:
        emit(
            "QUEST_EXPIRED",
            6,
            f"UNANSWERED QUEST: '{q.title}' expired unanswered. {note}",
            [],
            q.sponsor_settlement_id,
        )


def _post_quest(
    world: World,
    quest_type: str,
    title: str,
    trigger_condition: str,
    x: float,
    y: float,
    target_id: int | str | None,
    sponsor_id: int | None,
    min_tier: int,
    urgency: int,
    duration: int,
    emit: EmitFn,
    announce: bool = False,
) -> Quest:
    qid = world.allocate_quest_id()
    q = Quest(
        id=qid,
        quest_type=quest_type,
        title=title,
        trigger_condition=trigger_condition,
        x=round(x, 1),
        y=round(y, 1),
        target_id=target_id,
        sponsor_settlement_id=sponsor_id,
        min_tier=min_tier,
        urgency=urgency,
        status="OPEN",
        posted_year=world.year,
        expires_year=world.year + duration,
    )
    world.quests[qid] = q
    if announce:
        emit(
            "QUEST_POSTED",
            7 if urgency >= 8 else 6,
            f"QUEST POSTED (Tier {min_tier}+): '{title}' — triggered by {trigger_condition}.",
            [],
            sponsor_id,
        )
    return q


def _live_quests(world: World) -> list[Quest]:
    """Maintain a fast list of non-terminal (OPEN/CLAIMED) quests so historical quests aren't rescanned."""
    qdict = world.quests
    if not qdict:
        return []
    cached_len: int = world.__dict__.get("_q_live_len", -1)
    live: list[Quest] | None = world.__dict__.get("_q_live_list")
    if live is None or cached_len != len(qdict):
        live = [q for q in qdict.values() if q.status in ("OPEN", "CLAIMED")]
        world.__dict__["_q_live_list"] = live
        world.__dict__["_q_live_len"] = len(qdict)
    else:
        live = [q for q in live if q.status in ("OPEN", "CLAIMED")]
        world.__dict__["_q_live_list"] = live
    return live


def generate_world_quests(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    force: bool = False,
) -> int:
    """
    Scan live world conditions to expire stale quests and post new authentic Quest contracts.
    Returns number of newly posted quests.
    """
    if not force and world.year % 3 != 0:
        return 0

    living = world.living_settlements()
    if not living:
        return 0

    # 1. Expire outdated or resolved OPEN quests
    active_keys: set[tuple[str, int | str | None]] = set()
    open_count = 0
    for q in _live_quests(world):
        if q.status == "OPEN":
            if not _condition_still_valid(world, q):
                q.status = "EXPIRED"
                continue
            if world.year >= q.expires_year:
                q.status = "EXPIRED"
                _apply_expiration_consequence(world, q, emit)
                continue
            open_count += 1
            active_keys.add((q.quest_type, q.target_id))
        elif q.status == "CLAIMED":
            active_keys.add((q.quest_type, q.target_id))

    if open_count >= MAX_OPEN_QUESTS:
        return 0

    posted = 0

    def can_add(qtype: str, tid: int | str | None) -> bool:
        return (open_count + posted) < MAX_OPEN_QUESTS and (qtype, tid) not in active_keys

    # (1) Demon Rift muncul -> Seal the Abyssal Rift
    for rift in sorted((r for r in world.abyssal_rifts.values() if r.active), key=lambda r: r.id):
        if can_add("SEAL_ABYSSAL_RIFT", rift.id):
            sp = _nearest_living_settlement(world, float(rift.x), float(rift.y))
            _post_quest(
                world,
                "SEAL_ABYSSAL_RIFT",
                f"Seal the Abyssal Rift at ({rift.x}, {rift.y})",
                "active Abyssal Rift",
                float(rift.x),
                float(rift.y),
                rift.id,
                sp.id if sp else None,
                min_tier=3,
                urgency=9,
                duration=28,
                emit=emit,
                announce=True,
            )
            active_keys.add(("SEAL_ABYSSAL_RIFT", rift.id))
            posted += 1

    # (2) Ancient technology hilang -> Recover Lost Knowledge
    if world.lost_techs:
        ruin_regs = [r for r in world.regions.values() if r.buried_techs & world.lost_techs]
        for reg in sorted(ruin_regs, key=lambda r: r.id)[:2]:
            if can_add("RECOVER_LOST_KNOWLEDGE", reg.id):
                sp = _nearest_living_settlement(world, reg.x, reg.y)
                _post_quest(
                    world,
                    "RECOVER_LOST_KNOWLEDGE",
                    f"Recover Lost Knowledge in {reg.name}",
                    "civilization-wide lost technology",
                    reg.x,
                    reg.y,
                    reg.id,
                    sp.id if sp else None,
                    min_tier=3,
                    urgency=9,
                    duration=45,
                    emit=emit,
                    announce=True,
                )
                active_keys.add(("RECOVER_LOST_KNOWLEDGE", reg.id))
                posted += 1

    # (3) Infernal Pact aktif -> Free the Enslaved
    for fac in sorted(world.living_factions(), key=lambda f: f.id):
        if fac.has_infernal_pact and can_add("FREE_THE_ENSLAVED", fac.id):
            cap = world.settlements.get(fac.capital_settlement_id)
            if cap and cap.alive:
                _post_quest(
                    world,
                    "FREE_THE_ENSLAVED",
                    f"Free the Enslaved of {fac.name}",
                    "active Infernal Pact soul-tax",
                    cap.x,
                    cap.y,
                    fac.id,
                    cap.id,
                    min_tier=3,
                    urgency=8,
                    duration=35,
                    emit=emit,
                    announce=(rng.random() < 0.35),
                )
                active_keys.add(("FREE_THE_ENSLAVED", fac.id))
                posted += 1
                break

    # (4) Active Lich Lord -> Hunt Lich Phylactery
    for st in sorted(living, key=lambda s: s.id):
        r = world.characters.get(st.ruler_id) if st.ruler_id else None
        if r and r.alive and r.is_lich and can_add("HUNT_LICH_PHYLACTERY", st.id):
            _post_quest(
                world,
                "HUNT_LICH_PHYLACTERY",
                f"Destroy Lich Lord {r.name}'s Phylactery in {st.name}",
                "undying Lich sovereignty",
                st.x,
                st.y,
                st.id,
                st.id,
                min_tier=3,
                urgency=9,
                duration=45,
                emit=emit,
                announce=True,
            )
            active_keys.add(("HUNT_LICH_PHYLACTERY", st.id))
            posted += 1

    # (4b) Exposed Vampire Night Courts & Active Lycanthrope Alpha Packs
    for cv in sorted(world.vampire_covens.values(), key=lambda c: c.id):
        if cv.status == "NIGHT_COURT" and can_add("HUNT_VAMPIRE_COVEN", cv.id):
            sp_town = _nearest_living_settlement(world, cv.x, cv.y)
            _post_quest(
                world,
                "HUNT_VAMPIRE_COVEN",
                f"Stake Vampire Lord {cv.lord_name} of {cv.name}",
                f"open Night Court terrorizing {cv.settlement_name}",
                cv.x,
                cv.y,
                cv.id,
                sp_town.id if sp_town else cv.settlement_id,
                min_tier=2,
                urgency=8,
                duration=35,
                emit=emit,
                announce=False,
            )
            active_keys.add(("HUNT_VAMPIRE_COVEN", cv.id))
            posted += 1

    for pk in sorted(world.lycan_packs.values(), key=lambda p: p.id):
        if pk.status in ("ROAMING", "HOLD_RULED") and can_add("HUNT_LYCAN_ALPHA", pk.id):
            sp_town = _nearest_living_settlement(world, pk.x, pk.y)
            _post_quest(
                world,
                "HUNT_LYCAN_ALPHA",
                f"Hunt {pk.alpha_name} of {pk.name} ({pk.variant}s)",
                f"lycanthrope raids across the {pk.biome.lower()} wilds",
                pk.x,
                pk.y,
                pk.id,
                sp_town.id if sp_town else None,
                min_tier=2,
                urgency=7,
                duration=30,
                emit=emit,
                announce=False,
            )
            active_keys.add(("HUNT_LYCAN_ALPHA", pk.id))
            posted += 1

    # (5) Noble family mengalami konflik -> 50/50 split between NOBLE_RESCUE and NOBLE_ASSASSINATION
    active_wars = sorted((w for w in world.wars.values() if w.active), key=lambda w: w.id)
    for war in active_wars[:2]:
        if ("NOBLE_RESCUE", war.id) in active_keys or ("NOBLE_ASSASSINATION", war.id) in active_keys:
            continue
        fa = world.factions.get(war.attacker_faction_id)
        fb = world.factions.get(war.defender_faction_id)
        if not fa or not fb or not fa.alive or not fb.alive:
            continue
        is_rescue = rng.random() < 0.50
        qtype = "NOBLE_RESCUE" if is_rescue else "NOBLE_ASSASSINATION"
        if not can_add(qtype, war.id):
            continue
        target_fac = fb if is_rescue else fa
        cap = world.settlements.get(target_fac.capital_settlement_id)
        if not cap or not cap.alive:
            continue
        title = (
            f"Rescue Besieged Nobles of House {fb.ruling_house} in {cap.name}"
            if is_rescue
            else f"Assassinate Warlord of House {fa.ruling_house} in {cap.name}"
        )
        _post_quest(
            world,
            qtype,
            title,
            f"noble war between {fa.name} and {fb.name}",
            cap.x,
            cap.y,
            war.id,
            fb.capital_settlement_id,
            min_tier=2,
            urgency=7,
            duration=24,
            emit=emit,
            announce=(rng.random() < 0.25),
        )
        active_keys.add((qtype, war.id))
        posted += 1

    # (6) Monster population meningkat -> Hunt the Beast
    if world.eco_zones:
        surging: list[tuple[float, str, str]] = []
        for zid, zone in world.eco_zones.items():
            for sp, val in zone.apex_populations.items():
                if sp not in world.extinct_species and val >= 64.0:
                    surging.append((val, zid, sp))
        surging.sort(key=lambda item: item[0], reverse=True)
        for val, zid, sp in surging[:2]:
            tid = f"{zid}:{sp}"
            if can_add("HUNT_THE_BEAST", tid):
                zone = world.eco_zones[zid]
                sp_town = _nearest_living_settlement(world, zone.center_x, zone.center_y)
                _post_quest(
                    world,
                    "HUNT_THE_BEAST",
                    f"Hunt the {sp} of {zid.replace('_', ' ')}",
                    f"surging {sp} population ({int(val)}/100)",
                    zone.center_x,
                    zone.center_y,
                    tid,
                    sp_town.id if sp_town else None,
                    min_tier=1,
                    urgency=6 if val < 78.0 else 7,
                    duration=30,
                    emit=emit,
                    announce=False,
                )
                active_keys.add(("HUNT_THE_BEAST", tid))
                posted += 1

    # (7) Caravan / Trade Route diserang -> Protect the Trade Route
    # Priority A: Severed inter-settlement TradeRoutes (War Blockade, Kraken, Rift, Apex, Banditry)
    disrupted_routes = sorted(
        (
            r
            for r in world.trade_routes.values()
            if r.status == "DISRUPTED" and r.disruption_cause and "diplomatic embargo" not in r.disruption_cause
        ),
        key=lambda r: (r.dependency, -r.id),
        reverse=True,
    )
    for tr in disrupted_routes[:2]:
        exp = world.settlements.get(tr.exporter_settlement_id)
        imp = world.settlements.get(tr.importer_settlement_id)
        if not exp or not imp or not exp.alive or not imp.alive:
            continue
        tid = f"route:{tr.id}"
        if can_add("PROTECT_TRADE_ROUTE", tid):
            mx = 0.5 * (exp.x + imp.x)
            my = 0.5 * (exp.y + imp.y)
            urg = 8 if tr.dependency >= 0.45 else 7
            _post_quest(
                world,
                "PROTECT_TRADE_ROUTE",
                f"Reopen {tr.commodity_label} Route ({exp.name} -> {imp.name})",
                tr.disruption_cause or "trade route blockade",
                mx,
                my,
                tid,
                imp.id,
                min_tier=2 if tr.dependency >= 0.45 else 1,
                urgency=urg,
                duration=22,
                emit=emit,
                announce=(tr.dependency >= 0.45),
            )
            active_keys.add(("PROTECT_TRADE_ROUTE", tid))
            posted += 1

    # Priority B: Coastal Kraken trade blockade OR Black Network smuggling cell in a prosperous city
    blocked_zones = [z for z in world.eco_zones.values() if z.biome == Biome.COASTAL and world.year <= z.trade_blocked_until]
    for z in blocked_zones[:1]:
        tid = f"zone:{z.id}"
        if can_add("PROTECT_TRADE_ROUTE", tid):
            sp_town = _nearest_living_settlement(world, z.center_x, z.center_y)
            _post_quest(
                world,
                "PROTECT_TRADE_ROUTE",
                f"Protect Maritime Trade Route off {sp_town.name if sp_town else z.id}",
                "coastal sea-lane attacks",
                z.center_x,
                z.center_y,
                tid,
                sp_town.id if sp_town else None,
                min_tier=1,
                urgency=7,
                duration=22,
                emit=emit,
                announce=False,
            )
            active_keys.add(("PROTECT_TRADE_ROUTE", tid))
            posted += 1

    zhent = world.shadow_orders.get("black_network")
    if zhent and zhent.cell_settlement_ids:
        for sid in sorted(zhent.cell_settlement_ids)[:1]:
            st = world.settlements.get(sid)
            if st and st.alive and can_add("PROTECT_TRADE_ROUTE", sid):
                _post_quest(
                    world,
                    "PROTECT_TRADE_ROUTE",
                    f"Protect Caravan Routes to {st.name}",
                    "Black Network caravan raids",
                    st.x,
                    st.y,
                    sid,
                    sid,
                    min_tier=1,
                    urgency=6,
                    duration=24,
                    emit=emit,
                    announce=False,
                )
                active_keys.add(("PROTECT_TRADE_ROUTE", sid))
                posted += 1

    # (8) Ancient Ruins ditemukan -> Explore Ancient Ruins (Living Dungeons first, else unsettled ruin regions)
    ready_dungeons = [
        d
        for d in world.dungeons.values()
        if d.status != "DEPLETED"
        and (world.year - d.created_year) >= 120
        and (world.year - d.last_delve_year) >= 150
    ]
    dungeon_posted = False
    if ready_dungeons and rng.random() < 0.65:
        d = rng.choice(ready_dungeons)
        tid = f"dungeon:{d.id}"
        if can_add("EXPLORE_ANCIENT_RUINS", tid):
            sp_town = _nearest_living_settlement(world, d.x, d.y)
            next_layer = d.layers_explored + 1
            seal_hint = "sealed ancient sanctum" if (next_layer >= d.max_layers and d.sealed_threat) else "buried ruin vaults"
            _post_quest(
                world,
                "EXPLORE_ANCIENT_RUINS",
                f"Delve {d.name} (Layer {next_layer}/{d.max_layers})",
                seal_hint,
                d.x,
                d.y,
                tid,
                sp_town.id if sp_town else None,
                min_tier=min(3, d.danger_tier),
                urgency=7 if (next_layer >= d.max_layers and d.sealed_threat) else 6,
                duration=35,
                emit=emit,
                announce=False,
            )
            active_keys.add(("EXPLORE_ANCIENT_RUINS", tid))
            posted += 1
            dungeon_posted = True

    ruin_sites = [
        r
        for r in world.regions.values()
        if r.discovered and r.settled_by is None and (r.relic_richness >= 1.25 or r.buried_techs)
    ]
    if not dungeon_posted and ruin_sites:
        reg = rng.choice(ruin_sites)
        if can_add("EXPLORE_ANCIENT_RUINS", reg.id):
            sp_town = _nearest_living_settlement(world, reg.x, reg.y)
            _post_quest(
                world,
                "EXPLORE_ANCIENT_RUINS",
                f"Explore Ancient Ruins of {reg.name}",
                "discovered ancient ruins",
                reg.x,
                reg.y,
                reg.id,
                sp_town.id if sp_town else None,
                min_tier=1,
                urgency=5,
                duration=35,
                emit=emit,
                announce=False,
            )
            active_keys.add(("EXPLORE_ANCIENT_RUINS", reg.id))
            posted += 1

    # (9) Active Cult of the Wyrm cell -> Purge Shadow Cell
    cult = world.shadow_orders.get("cult_of_the_wyrm")
    if cult and cult.cell_settlement_ids:
        sid = sorted(cult.cell_settlement_ids)[0]
        st = world.settlements.get(sid)
        tid = f"cult_of_the_wyrm:{sid}"
        if st and st.alive and can_add("PURGE_SHADOW_CELL", tid):
            _post_quest(
                world,
                "PURGE_SHADOW_CELL",
                f"Purge Cult of the Wyrm Cell in {st.name}",
                "covert Cult of the Wyrm infiltration",
                st.x,
                st.y,
                tid,
                sid,
                min_tier=2,
                urgency=7,
                duration=28,
                emit=emit,
                announce=False,
            )
            active_keys.add(("PURGE_SHADOW_CELL", tid))
            posted += 1

    return posted


def claim_best_quest_for_party(
    world: World,
    party: AdventuringParty,
    party_tier: int,
    rng: random.Random,
    emit: EmitFn,
) -> Quest | None:
    """Claim the highest-priority OPEN Quest matching the party's Tier & proximity."""
    open_quests = [q for q in _live_quests(world) if q.status == "OPEN" and _condition_still_valid(world, q)]
    if not open_quests:
        generate_world_quests(world, rng, emit, force=True)
        open_quests = [q for q in _live_quests(world) if q.status == "OPEN" and _condition_still_valid(world, q)]
    if not open_quests:
        return None

    # Prefer quests at or below party's tier (Tier 3-4 prioritize escalated/world quests!)
    eligible = [q for q in open_quests if q.min_tier <= party_tier]
    if not eligible:
        eligible = [q for q in open_quests if q.min_tier <= party_tier + 1]
    if not eligible:
        eligible = open_quests

    scored: list[tuple[float, Quest]] = []
    for q in eligible:
        dist = math.hypot(q.x - party.x, q.y - party.y)
        tier_fit = 3.0 if q.min_tier == party_tier else (1.5 if q.min_tier < party_tier else -1.5)
        escalation_bonus = q.failed_attempts * 2.5 if party_tier >= 3 else -q.failed_attempts * 1.5
        score = q.urgency * 1.3 + tier_fit + escalation_bonus - (dist * 0.08) + rng.uniform(0.0, 1.5)
        scored.append((score, q))

    scored.sort(key=lambda item: item[0], reverse=True)
    chosen = scored[0][1]
    chosen.status = "CLAIMED"
    chosen.claimed_by_party_id = party.id
    party.quest_id = chosen.id
    party.quest_type = chosen.quest_type
    party.quest_label = chosen.title
    party.quest_target_id = chosen.target_id
    party.target_x = chosen.x
    party.target_y = chosen.y
    party.quest_tier = max(party_tier, chosen.min_tier)
    return chosen


def complete_quest(world: World, quest_id: int | None) -> None:
    if quest_id is None:
        return
    q = world.quests.get(quest_id)
    if q is not None and q.status == "CLAIMED":
        q.status = "COMPLETED"
        q.completed_year = world.year


def reopen_escalated_quest_after_tpk(
    world: World,
    quest_id: int | None,
    fallen_party_name: str,
    emit: EmitFn,
) -> Quest | None:
    """When a party TPKs on a Quest, reopen it with escalated urgency/bounty & higher Tier requirement."""
    if quest_id is None:
        return None
    q = world.quests.get(quest_id)
    if q is None or q.status != "CLAIMED":
        return None

    q.failed_attempts += 1
    q.claimed_by_party_id = None
    if not _condition_still_valid(world, q):
        q.status = "EXPIRED"
        return q

    q.status = "OPEN"
    q.urgency = min(10, q.urgency + 2)
    q.min_tier = min(4, max(q.min_tier, 3))
    q.expires_year = max(q.expires_year, world.year + 35)
    emit(
        "QUEST_ESCALATED",
        7,
        f"QUEST ESCALATED (Tier {q.min_tier}+): After the TPK of {fallen_party_name}, '{q.title}' was reposted "
        f"with higher bounty ({q.failed_attempts} fallen party/parties)!",
        [],
        q.sponsor_settlement_id,
    )
    return q


def serialize_active_quests(world: World) -> list[dict[str, object]]:
    """Compact snapshot list of OPEN & CLAIMED Quests for Web Visualizer '!' map markers."""
    return [
        {
            "id": q.id,
            "questType": q.quest_type,
            "title": q.title,
            "x": q.x,
            "y": q.y,
            "status": q.status,
            "minTier": q.min_tier,
            "failedAttempts": q.failed_attempts,
        }
        for q in sorted(
            (qt for qt in world.quests.values() if qt.status in ("OPEN", "CLAIMED")),
            key=lambda qt: qt.id,
        )
    ]
