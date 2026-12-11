"""World Councils, Multilateral Summits, Binding Treaties & Rogue State Enforcement.

Pure-Python, deterministic 5-year tick subsystem wiring into:
  - diplomacy.py & warfare.py (multilateral coalitions, +15% crusade bonus, Congress of Partition truces & buffer states, Coalition Enforcement Wars)
  - weave.py & arcane_research.py (Arcane Restraint bans Forbidden Rituals/Experiments & speeds Weave recovery)
  - corsairs.py & trade.py (Maritime Anti-Pirate League cuts piracy; Continental Trade Accord lifts embargoes)
  - ambitions.py & wonders.py (ruler psychology drives AYE/NAY voting; Great Wonder cities host historic Summits)
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Callable

from simworld.diplomacy import get_or_create_relation
from simworld.lichdom import is_faction_lich_ruled
from simworld.models import (
    Biome,
    Character,
    DiplomacyStatus,
    Faction,
    FactionTier,
    MultilateralTreaty,
    Settlement,
    World,
    WorldCouncil,
)
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]
DeclareWarFn = Callable[..., object]
SpawnCharFn = Callable[..., Character]
CreateFactionFn = Callable[..., Faction]


@dataclass(frozen=True, slots=True)
class CouncilSpec:
    id: str
    title_prefix: str
    treaty_prefix: str
    duration_years: int
    effect_summary: str


COUNCIL_CATALOG: dict[str, CouncilSpec] = {
    "ANTI_LICH_COALITION": CouncilSpec(
        id="ANTI_LICH_COALITION",
        title_prefix="Anti-Lich Conclave",
        treaty_prefix="Grand Anti-Lich Coalition",
        duration_years=50,
        effect_summary="Allies signatories, grants +15% military strength vs Lich/Undead realms & coordinates crusades",
    ),
    "ARCANE_RESTRAINT": CouncilSpec(
        id="ARCANE_RESTRAINT",
        title_prefix="Arcane Restraint Conclave",
        treaty_prefix="Arcane Restraint Accord",
        duration_years=65,
        effect_summary="Bans Forbidden Rituals & Experiments (-80% attempts), +0.35/yr Weave recovery; violators branded Rogue",
    ),
    "CONGRESS_OF_PARTITION": CouncilSpec(
        id="CONGRESS_OF_PARTITION",
        title_prefix="Congress of Partition",
        treaty_prefix="Grand Partition & Peace Charter",
        duration_years=45,
        effect_summary="Enforces 30-year continental truce among signatories, eases grudges & liberates frontier buffer states",
    ),
    "ANTI_FIEND_CRUSADE": CouncilSpec(
        id="ANTI_FIEND_CRUSADE",
        title_prefix="Sacred Anti-Fiend Conclave",
        treaty_prefix="Sacred Anti-Fiend Pact",
        duration_years=50,
        effect_summary="Allies signatories, grants +15% military strength vs Fiends/Infernal Pacts & strengthens devotion",
    ),
    "MARITIME_LEAGUE": CouncilSpec(
        id="MARITIME_LEAGUE",
        title_prefix="Maritime Congress",
        treaty_prefix="Anti-Pirate Maritime League",
        duration_years=55,
        effect_summary="-45% pirate sea risk, weakens Pirate Haven fleets (-8/5y) & bans Privateer Marque for signatories",
    ),
    "CONTINENTAL_TRADE_ACCORD": CouncilSpec(
        id="CONTINENTAL_TRADE_ACCORD",
        title_prefix="Continental Trade Summit",
        treaty_prefix="Free-Seas & Trade Accord",
        duration_years=50,
        effect_summary="Lifts embargoes among signatories, opens Trade Pacts, lowers trade unrest & grants +8% economy stability",
    ),
}

ALL_COUNCIL_TYPES: tuple[str, ...] = tuple(COUNCIL_CATALOG.keys())


def _append_hist(lst: list[str], entry: str) -> None:
    lst.append(entry)
    if len(lst) > 8:
        del lst[:-8]


# ------------------------------------------------------------------
# 1. Fast O(1) Cache Layer (preserves 10,000-year performance)
# ------------------------------------------------------------------
def invalidate_council_cache(world: World) -> None:
    world.__dict__["_councils_cache_dirty"] = True


def _ensure_cache(world: World) -> dict[str, object]:
    d = world.__dict__
    if not d.get("_councils_cache_dirty", True) and "_councils_cache" in d:
        return d["_councils_cache"]  # type: ignore[return-value]

    active_treaties: list[MultilateralTreaty] = []
    active_by_type: dict[str, list[MultilateralTreaty]] = {}
    treaty_count_by_fid: dict[int, int] = {}
    rogue_fids: set[int] = set()
    arcane_bound_fids: set[int] = set()
    maritime_bound_fids: set[int] = set()
    trade_accord_fids: set[int] = set()
    anti_lich_fids: set[int] = set()
    anti_fiend_fids: set[int] = set()
    partition_signatories: list[set[int]] = []
    hosted_by_sid: dict[int, str] = {}

    for c in sorted(world.world_councils.values(), key=lambda x: x.id):
        hosted_by_sid[c.host_settlement_id] = c.name

    for tr in world.multilateral_treaties.values():
        if not tr.active:
            continue
        active_treaties.append(tr)
        active_by_type.setdefault(tr.treaty_type, []).append(tr)
        vset = set(tr.violator_faction_ids)
        rogue_fids.update(vset)
        valid_sigs = [fid for fid in tr.signatory_faction_ids if fid not in vset]
        for fid in valid_sigs:
            treaty_count_by_fid[fid] = treaty_count_by_fid.get(fid, 0) + 1
        if tr.treaty_type == "ARCANE_RESTRAINT":
            arcane_bound_fids.update(valid_sigs)
        elif tr.treaty_type == "MARITIME_LEAGUE":
            maritime_bound_fids.update(valid_sigs)
        elif tr.treaty_type == "CONTINENTAL_TRADE_ACCORD":
            trade_accord_fids.update(valid_sigs)
        elif tr.treaty_type == "ANTI_LICH_COALITION":
            anti_lich_fids.update(valid_sigs)
        elif tr.treaty_type == "ANTI_FIEND_CRUSADE":
            anti_fiend_fids.update(valid_sigs)
        elif tr.treaty_type == "CONGRESS_OF_PARTITION":
            partition_signatories.append(set(valid_sigs))

    cache: dict[str, object] = {
        "active_treaties": active_treaties,
        "active_by_type": active_by_type,
        "treaty_count_by_fid": treaty_count_by_fid,
        "rogue_fids": rogue_fids,
        "arcane_bound_fids": arcane_bound_fids,
        "maritime_bound_fids": maritime_bound_fids,
        "trade_accord_fids": trade_accord_fids,
        "anti_lich_fids": anti_lich_fids,
        "anti_fiend_fids": anti_fiend_fids,
        "partition_signatories": partition_signatories,
        "hosted_by_sid": hosted_by_sid,
    }
    d["_councils_cache"] = cache
    d["_councils_cache_dirty"] = False
    return cache


def get_active_treaties(world: World) -> list[MultilateralTreaty]:
    if not world.multilateral_treaties:
        return []
    return _ensure_cache(world)["active_treaties"]  # type: ignore[return-value]


def is_arcane_restraint_active(world: World) -> bool:
    if not world.multilateral_treaties:
        return False
    abt: dict[str, list[MultilateralTreaty]] = _ensure_cache(world)["active_by_type"]  # type: ignore[assignment]
    return bool(abt.get("ARCANE_RESTRAINT"))


def is_faction_bound_by_arcane_restraint(world: World, faction_id: int) -> bool:
    if not world.multilateral_treaties:
        return False
    bound: set[int] = _ensure_cache(world)["arcane_bound_fids"]  # type: ignore[assignment]
    return faction_id in bound


def is_faction_bound_by_maritime_league(world: World, faction_id: int) -> bool:
    if not world.multilateral_treaties:
        return False
    bound: set[int] = _ensure_cache(world)["maritime_bound_fids"]  # type: ignore[assignment]
    return faction_id in bound


def get_council_weave_regen_bonus(world: World) -> float:
    return 0.35 if is_arcane_restraint_active(world) else 0.0


def get_maritime_league_pirate_reduction(world: World) -> float:
    if not world.multilateral_treaties:
        return 0.0
    abt: dict[str, list[MultilateralTreaty]] = _ensure_cache(world)["active_by_type"]  # type: ignore[assignment]
    return 0.45 if abt.get("MARITIME_LEAGUE") else 0.0


def get_faction_trade_accord_bonus(world: World, faction_id: int) -> float:
    if not world.multilateral_treaties:
        return 0.0
    fids: set[int] = _ensure_cache(world)["trade_accord_fids"]  # type: ignore[assignment]
    return 0.08 if faction_id in fids else 0.0


def is_faction_rogue_state(world: World, faction_id: int) -> bool:
    if not world.multilateral_treaties:
        return False
    rogues: set[int] = _ensure_cache(world)["rogue_fids"]  # type: ignore[assignment]
    return faction_id in rogues


def get_faction_council_military_bonus(
    world: World,
    faction_id: int,
    enemy_faction_id: int,
    *,
    vs_lich: bool = False,
    vs_fiend: bool = False,
) -> float:
    """Return +15% coalition crusade bonus when fighting a Lich, Fiend/Infernal, or Rogue State."""
    if not world.multilateral_treaties:
        return 0.0
    cache = _ensure_cache(world)
    if vs_lich and faction_id in cache["anti_lich_fids"]:  # type: ignore[operator]
        return 0.15
    if vs_fiend and faction_id in cache["anti_fiend_fids"]:  # type: ignore[operator]
        return 0.15
    rogues: set[int] = cache["rogue_fids"]  # type: ignore[assignment]
    if enemy_faction_id in rogues and faction_id not in rogues:
        tcounts: dict[int, int] = cache["treaty_count_by_fid"]  # type: ignore[assignment]
        if tcounts.get(faction_id, 0) > 0:
            return 0.15
    return 0.0


def check_war_declaration_treaty_violation(
    world: World,
    attacker_id: int,
    defender_id: int,
    casus_belli: str,
    emit: EmitFn,
) -> bool:
    """Flag attacker as a Rogue State if they declare war on a fellow signatory of an active peace/coalition treaty."""
    if not world.multilateral_treaties or casus_belli == "treaty_enforcement":
        return False
    if is_faction_rogue_state(world, defender_id):
        return False
    violated = False
    for tr in list(get_active_treaties(world)):
        if tr.treaty_type not in ("CONGRESS_OF_PARTITION", "ANTI_LICH_COALITION", "ANTI_FIEND_CRUSADE"):
            continue
        if attacker_id in tr.signatory_faction_ids and defender_id in tr.signatory_faction_ids:
            if attacker_id not in tr.violator_faction_ids and defender_id not in tr.violator_faction_ids:
                record_treaty_violation(
                    world,
                    attacker_id,
                    tr.treaty_type,
                    f"launching an unprovoked war against fellow signatory {world.factions[defender_id].name if defender_id in world.factions else 'ally'}",
                    emit,
                    treaty_id=tr.id,
                )
                violated = True
    return violated


def get_settlement_council_snapshot_fields(
    world: World,
    settlement_id: int,
    faction_id: int,
) -> tuple[int, bool, str | None]:
    if not world.world_councils and not world.multilateral_treaties:
        return 0, False, None
    cache = _ensure_cache(world)
    tcounts: dict[int, int] = cache["treaty_count_by_fid"]  # type: ignore[assignment]
    rogues: set[int] = cache["rogue_fids"]  # type: ignore[assignment]
    hosted: dict[int, str] = cache["hosted_by_sid"]  # type: ignore[assignment]
    return tcounts.get(faction_id, 0), (faction_id in rogues), hosted.get(settlement_id)


# ------------------------------------------------------------------
# 2. Rogue State Violations & Sanctions
# ------------------------------------------------------------------
def record_treaty_violation(
    world: World,
    violator_faction_id: int,
    treaty_type: str,
    reason: str,
    emit: EmitFn | None = None,
    *,
    treaty_id: int | None = None,
) -> MultilateralTreaty | None:
    """Brand a signatory faction as a Rogue/Pariah State, triggering mass diplomatic embargoes & relation penalties."""
    target_treaty: MultilateralTreaty | None = None
    for tr in get_active_treaties(world):
        if treaty_id is not None and tr.id != treaty_id:
            continue
        if tr.treaty_type == treaty_type and violator_faction_id in tr.signatory_faction_ids:
            target_treaty = tr
            break
    if target_treaty is None:
        return None
    if violator_faction_id in target_treaty.violator_faction_ids:
        return target_treaty

    vfac = world.factions.get(violator_faction_id)
    vname = vfac.name if vfac else f"Realm #{violator_faction_id}"
    target_treaty.violator_faction_ids.append(violator_faction_id)
    target_treaty.violator_names.append(vname)
    world.treaty_violations_total += 1
    _append_hist(target_treaty.history, f"Y{world.year}: {vname} branded Rogue State ({reason})")
    invalidate_council_cache(world)

    # Immediate diplomatic sanctions: fellow signatories embargo and condemn the Rogue State
    for sid in target_treaty.signatory_faction_ids:
        if sid == violator_faction_id or sid in target_treaty.violator_faction_ids:
            continue
        sf = world.factions.get(sid)
        if sf is None or not sf.alive:
            continue
        rel = get_or_create_relation(world, sid, violator_faction_id)
        rel.score = clamp(rel.score - 28.0, -100.0, 100.0)
        rel.grudge += 18.0
        rel.embargo = True
        if rel.status == DiplomacyStatus.ALLIED:
            rel.status = DiplomacyStatus.NEUTRAL

    if emit is not None:
        emit(
            "TREATY_VIOLATED",
            8,
            f"ROGUE STATE BRANDED: {vname} defied the {target_treaty.name} by {reason}! "
            f"Signatory realms imposed multilateral embargoes and denounced them as a Pariah State.",
            [vfac.ruler_id] if (vfac and vfac.ruler_id) else [],
            vfac.capital_settlement_id if vfac else target_treaty.host_settlement_id,
        )
    return target_treaty


# ------------------------------------------------------------------
# 3. Host Selection, Ruler-Psychology Voting & Convening Summits
# ------------------------------------------------------------------
def _select_host_city(world: World, convener: Faction, exclude_fid: int | None = None) -> Settlement | None:
    """Pick the most prestigious non-corrupted city (preferring Great Wonder cities, Great Libraries, or convener capital)."""
    candidates = [
        s
        for s in world.living_settlements()
        if not s.is_necropolis and not s.is_apocalyptic_cult and (exclude_fid is None or s.faction_id != exclude_fid)
    ]
    if not candidates:
        candidates = world.living_settlements()
    if not candidates:
        return None

    wonder_sids: set[int] = set()
    for w in world.great_wonders.values():
        if w.status == "COMPLETED" and not w.category == "FORBIDDEN":
            wonder_sids.add(w.settlement_id)

    def _score(s: Settlement) -> float:
        sc = s.population / 500.0
        if s.id in wonder_sids:
            sc += 8.0
        if s.archive_level >= 2:
            sc += 3.0
        if s.urban_tier == "City":
            sc += 2.5
        if s.id == convener.capital_settlement_id:
            sc += 2.0
        return sc

    return max(candidates, key=lambda s: (_score(s), -s.id))


def _evaluate_faction_vote(
    world: World,
    f: Faction,
    council_type: str,
    target_fid: int | None,
    rng: random.Random,
) -> str:
    """Compute a faction's AYE / NAY / ABSTAIN vote from realm interests + ruler personality traits/flaws/ambition."""
    if target_fid is not None and f.id == target_fid:
        return "NAY"

    ruler = world.characters.get(f.ruler_id) if f.ruler_id else None
    traits = set(ruler.personality_traits) if (ruler and ruler.alive) else set()
    flaws = set(ruler.flaws) if (ruler and ruler.alive) else set()
    amb = ruler.ambition_id if (ruler and ruler.alive) else None
    ftowns = world.faction_settlements(f.id)

    score = 0.25 + rng.uniform(-0.22, 0.22)

    # Civic & cooperative ruler psychology
    if "just" in traits or "compassionate" in traits:
        score += 0.45
    if "honest" in traits or "patient" in traits or "gregarious" in traits:
        score += 0.22
    if "trusting" in traits or "humble" in traits:
        score += 0.15
    if "arrogant" in traits or "arbitrary" in traits or "stubborn" in traits:
        score -= 0.30
    if "deceitful" in traits or "cynical" in traits or "paranoid" in traits:
        score -= 0.28
    if "GOD_COMPLEX" in flaws or "SUPERIORITY_COMPLEX" in flaws:
        score -= 0.32
    if "HERO_COMPLEX" in flaws or "MESSIAH_COMPLEX" in flaws:
        score += 0.25

    # Summit-specific geopolitical interests
    if council_type == "ANTI_LICH_COALITION":
        if is_faction_lich_ruled(world, f):
            return "NAY"
        if f.has_infernal_pact:
            score -= 0.65
        else:
            score += 0.50
        if "zealous" in traits or "brave" in traits:
            score += 0.30
    elif council_type == "ANTI_FIEND_CRUSADE":
        if f.has_infernal_pact or any(s.is_apocalyptic_cult for s in ftowns):
            return "NAY"
        score += 0.48
        if "zealous" in traits or "brave" in traits or amb == "DIVINE_HERALD":
            score += 0.35
    elif council_type == "ARCANE_RESTRAINT":
        avg_arc = (sum(s.arcane_level for s in ftowns) / len(ftowns)) if ftowns else 0.0
        if f.government_type == "Magocratic Conclave" or amb == "ARCANE_SUPREMACY":
            score -= 0.85
        elif avg_arc >= 5.5 and "ambitious" in traits:
            score -= 0.45
        else:
            score += 0.38
        if world.spellplague_count > 0 or world.weave_stability < 55.0:
            score += 0.30
    elif council_type == "CONGRESS_OF_PARTITION":
        if len(ftowns) >= 5 and ("ambitious" in traits or amb == "GRAND_CONQUEROR"):
            score -= 0.70  # Hegemons resist partition!
        else:
            score += 0.42
        if "forgiving" in traits or "content" in traits or "calm" in traits:
            score += 0.28
    elif council_type == "MARITIME_LEAGUE":
        has_coast = any(s.biome == Biome.COASTAL or "harbor" in s.buildings for s in ftowns)
        if any(s.is_pirate_republic for s in ftowns):
            return "NAY"
        score += 0.55 if has_coast else -0.10
        if f.tier == FactionTier.MERCHANT_REPUBLIC:
            score += 0.35
    elif council_type == "CONTINENTAL_TRADE_ACCORD":
        has_shock = any(s.trade_shock_years > 0 or s.trade_unrest >= 20.0 for s in ftowns)
        score += 0.45 if (has_shock or f.tier == FactionTier.MERCHANT_REPUBLIC) else 0.20
        if "greedy" in traits or amb == "HOARD_WEALTH":
            score += 0.20

    if score >= 0.20:
        return "AYE"
    if score <= -0.18:
        return "NAY"
    return "ABSTAIN"


def _apply_ratified_treaty_immediate_effects(
    world: World,
    treaty: MultilateralTreaty,
    rng: random.Random,
    emit: EmitFn,
    declare_war_fn: DeclareWarFn | None = None,
    spawn_char_fn: SpawnCharFn | None = None,
    create_faction_fn: CreateFactionFn | None = None,
    max_active_settlements: int = 20,
) -> None:
    """Apply immediate multilateral diplomatic, military, trade, and partition effects upon ratification."""
    sigs = [fid for fid in treaty.signatory_faction_ids if fid in world.factions and world.factions[fid].alive]
    ttype = treaty.treaty_type

    # 1. Bilateral diplomatic thaw / alliance / truce among signatories
    for i in range(len(sigs)):
        for j in range(i + 1, len(sigs)):
            rel = get_or_create_relation(world, sigs[i], sigs[j])
            if ttype in ("ANTI_LICH_COALITION", "ANTI_FIEND_CRUSADE"):
                if rel.status != DiplomacyStatus.AT_WAR:
                    rel.score = clamp(max(rel.score + 24.0, 52.0), -100.0, 100.0)
                    rel.status = DiplomacyStatus.ALLIED
            elif ttype == "CONGRESS_OF_PARTITION":
                rel.score = clamp(rel.score + 18.0, -100.0, 100.0)
                rel.grudge = max(0.0, rel.grudge - 15.0)
                if rel.status != DiplomacyStatus.ALLIED:
                    rel.status = DiplomacyStatus.TRUCE
                    rel.truce_until_year = max(rel.truce_until_year, world.year + 30)
            elif ttype == "CONTINENTAL_TRADE_ACCORD":
                rel.embargo = False
                rel.trade_pact = True
                rel.score = clamp(rel.score + 14.0, -100.0, 100.0)
            else:
                rel.score = clamp(rel.score + 12.0, -100.0, 100.0)

    # 2. Coordinated Coalition Crusade declaration for Anti-Lich / Anti-Fiend Summits
    if ttype in ("ANTI_LICH_COALITION", "ANTI_FIEND_CRUSADE") and treaty.target_faction_id and declare_war_fn is not None:
        target = world.factions.get(treaty.target_faction_id)
        if target and target.alive and sigs:
            already_fighting = any(
                w.active
                and (
                    (w.attacker_faction_id == target.id or w.defender_faction_id == target.id)
                )
                for w in world.wars.values()
            )
            if not already_fighting:
                # Strongest signatory leads the coalition crusade (allied signatories auto-join via declare_war!)
                leader_id = max(sigs, key=lambda fid: sum(s.population for s in world.faction_settlements(fid)))
                leader = world.factions[leader_id]
                cb = "anti_lich_coalition" if ttype == "ANTI_LICH_COALITION" else "anti_fiend_crusade"
                declare_war_fn(world, leader, target, cb, rng, emit)
                _append_hist(treaty.history, f"Y{world.year}: {leader.name} launched coalition crusade vs {target.name}")

    # 3. Anti-Fiend devotion uplift
    if ttype == "ANTI_FIEND_CRUSADE":
        for fid in sigs:
            for s in world.faction_settlements(fid):
                s.faith_devotion = round(min(1.0, s.faith_devotion + 0.10), 2)

    # 4. Continental Trade Accord unrest relief
    if ttype == "CONTINENTAL_TRADE_ACCORD":
        for fid in sigs:
            for s in world.faction_settlements(fid):
                s.trade_unrest = round(max(0.0, s.trade_unrest - 22.0), 1)

    # 5. Congress of Partition: end active wars among signatories + optional buffer City-State liberation!
    if ttype == "CONGRESS_OF_PARTITION":
        sig_set = set(sigs)
        for war in world.wars.values():
            if war.active and war.attacker_faction_id in sig_set and war.defender_faction_id in sig_set:
                war.active = False
                war.end_year = world.year
                war.outcome = f"settled by {treaty.name}"

        # Liberate 1 non-capital frontier city from an overextended realm (>= 4 living settlements) into an independent buffer state
        if spawn_char_fn is not None and create_faction_fn is not None:
            overextended = [
                f
                for f in world.living_factions()
                if len(world.faction_settlements(f.id)) >= 4
            ]
            if overextended:
                # Prefer a non-signatory hegemon or the largest realm
                target_heg = max(
                    overextended,
                    key=lambda f: (0 if f.id in sig_set else 1, len(world.faction_settlements(f.id)), -f.id),
                )
                towns = [s for s in world.faction_settlements(target_heg.id) if s.id != target_heg.capital_settlement_id]
                if towns:
                    cap = world.settlements.get(target_heg.capital_settlement_id)
                    # Furthest frontier city from capital becomes the neutralized Buffer State
                    buf_city = (
                        max(towns, key=lambda s: ((s.x - cap.x) ** 2 + (s.y - cap.y) ** 2, -s.id))
                        if cap
                        else towns[-1]
                    )
                    gov = spawn_char_fn(
                        world,
                        house="",
                        subrace_id=buf_city.subrace_id,
                        age=rng.randint(26, 40),
                        parent_id=None,
                        settlement_id=buf_city.id,
                        role="RULER",
                        rng=rng,
                    )
                    gov.level = max(gov.level, 5)
                    from simworld.abilities import ensure_subclass

                    ensure_subclass(world, gov)
                    buf_city.ruler_id = gov.id
                    buf_fac = create_faction_fn(world, buf_city, gov, rng)
                    buf_fac.name = f"Free Buffer City of {buf_city.name}"
                    buf_city.faction_id = buf_fac.id
                    # Neutral buffer state receives truces with all signatories
                    for sid in sigs:
                        rel = get_or_create_relation(world, buf_fac.id, sid)
                        rel.status = DiplomacyStatus.TRUCE
                        rel.truce_until_year = world.year + 30
                        rel.score = clamp(rel.score + 20.0, -100.0, 100.0)
                    _append_hist(
                        treaty.history,
                        f"Y{world.year}: Carved {buf_fac.name} from {target_heg.name} as a neutral buffer state",
                    )
                    emit(
                        "PARTITION_STATE_LIBERATED",
                        8,
                        f"CONGRESS OF PARTITION: Under the {treaty.name}, {buf_city.name} was severed from "
                        f"{target_heg.name} and chartered as the neutral {buf_fac.name} under {gov.name} (House {gov.house})!",
                        [gov.id],
                        buf_city.id,
                    )


def convene_world_council(
    world: World,
    council_type: str,
    trigger_reason: str,
    rng: random.Random,
    emit: EmitFn,
    *,
    target_faction_id: int | None = None,
    declare_war_fn: DeclareWarFn | None = None,
    spawn_char_fn: SpawnCharFn | None = None,
    create_faction_fn: CreateFactionFn | None = None,
    max_active_settlements: int = 20,
) -> tuple[WorldCouncil | None, MultilateralTreaty | None]:
    """Convene a named Grand Council at a prestigious host city, conduct ruler-psychology voting, and ratify any passing Treaty."""
    spec = COUNCIL_CATALOG.get(council_type)
    if spec is None:
        return None, None

    living_factions = sorted(world.living_factions(), key=lambda f: f.id)
    if len(living_factions) < 3:
        return None, None

    # Convener: strongest eligible realm not targeted by the council
    eligible_conveners = [
        f
        for f in living_factions
        if (target_faction_id is None or f.id != target_faction_id)
        and not (council_type == "ANTI_LICH_COALITION" and is_faction_lich_ruled(world, f))
        and not (council_type == "ANTI_FIEND_CRUSADE" and f.has_infernal_pact)
    ]
    if len(eligible_conveners) < 2:
        return None, None

    convener = max(
        eligible_conveners,
        key=lambda f: (sum(s.population for s in world.faction_settlements(f.id)), -f.id),
    )
    host = _select_host_city(world, convener, exclude_fid=target_faction_id)
    if host is None:
        return None, None

    target_fac = world.factions.get(target_faction_id) if target_faction_id else None

    ayes: list[str] = []
    aye_ids: list[int] = []
    nays: list[str] = []
    abstains: list[str] = []
    for f in living_factions:
        vote = _evaluate_faction_vote(world, f, council_type, target_faction_id, rng)
        if vote == "AYE":
            ayes.append(f.name)
            aye_ids.append(f.id)
        elif vote == "NAY":
            nays.append(f.name)
        else:
            abstains.append(f.name)

    cid = world.allocate_council_id()
    cname = f"{spec.title_prefix} of {host.name}"
    passed = len(ayes) >= 2 and len(ayes) >= len(nays)

    council = WorldCouncil(
        id=cid,
        council_type=council_type,
        name=cname,
        year=world.year,
        host_settlement_id=host.id,
        host_settlement_name=host.name,
        host_x=host.x,
        host_y=host.y,
        convener_faction_id=convener.id,
        convener_faction_name=convener.name,
        trigger_reason=trigger_reason,
        target_faction_id=target_faction_id,
        target_faction_name=target_fac.name if target_fac else None,
        ayes=ayes,
        nays=nays,
        abstains=abstains,
        passed=passed,
    )
    world.world_councils[cid] = council
    world.last_council_year = world.year
    world.last_council_by_type[council_type] = world.year

    # Prestige reward to the Host City's ruling house
    host_ruler = world.characters.get(host.ruler_id) if host.ruler_id else None
    if host_ruler is not None:
        nh = world.noble_houses.get(host_ruler.house)
        if nh is not None:
            nh.prestige = round(nh.prestige + 10.0, 1)

    emit(
        "COUNCIL_CONVENED",
        7,
        f"WORLD COUNCIL CONVENED: {convener.name} summoned {len(living_factions)} realms to the {cname} "
        f"({trigger_reason}). Vote tally: {len(ayes)} AYE, {len(nays)} NAY, {len(abstains)} ABSTAIN.",
        [cid_a for cid_a in (convener.ruler_id, host.ruler_id) if cid_a is not None],
        host.id,
    )

    if not passed:
        council.outcome_summary = f"Deadlocked ({len(ayes)} AYE vs {len(nays)} NAY); no treaty ratified."
        invalidate_council_cache(world)
        emit(
            "COUNCIL_DEADLOCKED",
            6,
            f"COUNCIL DEADLOCKED: The {cname} collapsed in acrimony ({len(ayes)} AYE vs {len(nays)} NAY) "
            f"without ratifying a binding accord.",
            [convener.ruler_id] if convener.ruler_id else [],
            host.id,
        )
        return council, None

    tid = world.allocate_treaty_id()
    tname = f"{spec.treaty_prefix} of {host.name}"
    treaty = MultilateralTreaty(
        id=tid,
        council_id=cid,
        treaty_type=council_type,
        name=tname,
        signed_year=world.year,
        expires_year=world.year + spec.duration_years,
        host_settlement_id=host.id,
        host_settlement_name=host.name,
        target_faction_id=target_faction_id,
        target_faction_name=target_fac.name if target_fac else None,
        signatory_faction_ids=aye_ids,
        signatory_names=list(ayes),
        effect_summary=spec.effect_summary,
        active=True,
        history=[f"Y{world.year}: Ratified by {len(ayes)} realms at {cname} (valid until Y{world.year + spec.duration_years})"],
    )
    world.multilateral_treaties[tid] = treaty
    council.treaty_id = tid
    council.outcome_summary = f"Ratified {tname} ({len(ayes)} signatories, until Y{treaty.expires_year})."
    invalidate_council_cache(world)

    emit(
        "TREATY_RATIFIED",
        8,
        f"TREATY RATIFIED: {len(ayes)} realms signed the {tname} at {host.name} "
        f"(binding until Year {treaty.expires_year}) — {spec.effect_summary}.",
        [convener.ruler_id] if convener.ruler_id else [],
        host.id,
    )

    _apply_ratified_treaty_immediate_effects(
        world,
        treaty,
        rng,
        emit,
        declare_war_fn=declare_war_fn,
        spawn_char_fn=spawn_char_fn,
        create_faction_fn=create_faction_fn,
        max_active_settlements=max_active_settlements,
    )
    invalidate_council_cache(world)
    return council, treaty


# ------------------------------------------------------------------
# 4. 5-Year Tick: Expiration, Ongoing Enforcement & Crisis Detection
# ------------------------------------------------------------------
def update_world_councils_5y(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    declare_war_fn: DeclareWarFn | None = None,
    spawn_char_fn: SpawnCharFn | None = None,
    create_faction_fn: CreateFactionFn | None = None,
    max_active_settlements: int = 20,
) -> None:
    """Every 5 years: expire old treaties, run Rogue State enforcement wars, apply ongoing effects, and check crisis triggers."""
    active = list(get_active_treaties(world))

    # 1. Expire elapsed treaties
    for tr in active:
        if world.year >= tr.expires_year:
            tr.active = False
            _append_hist(tr.history, f"Y{world.year}: Treaty expired after {world.year - tr.signed_year} years")
            invalidate_council_cache(world)
            emit(
                "TREATY_EXPIRED",
                4,
                f"TREATY EXPIRED: The {tr.name} lapsed in Year {world.year}, releasing its {len(tr.signatory_names)} signatories.",
                [],
                tr.host_settlement_id,
            )

    active = list(get_active_treaties(world))

    # 2. Ongoing effects: Maritime League weakens Pirate Havens; Trade Accord calms unrest
    if active:
        has_maritime = any(tr.treaty_type == "MARITIME_LEAGUE" for tr in active)
        if has_maritime and world.pirate_havens:
            for h in world.pirate_havens.values():
                if h.status in ("ACTIVE", "PRIVATEER"):
                    h.fleet_strength = round(max(15.0, h.fleet_strength - 8.0), 1)
        for tr in active:
            if tr.treaty_type == "CONTINENTAL_TRADE_ACCORD":
                vset = set(tr.violator_faction_ids)
                for fid in tr.signatory_faction_ids:
                    if fid in vset:
                        continue
                    for s in world.faction_settlements(fid):
                        if s.trade_unrest > 0.0:
                            s.trade_unrest = round(max(0.0, s.trade_unrest - 6.0), 1)

    # 3. Coalition Enforcement War against active Rogue / Pariah States
    if active and declare_war_fn is not None:
        active_wars_cnt = sum(1 for w in world.wars.values() if w.active)
        if active_wars_cnt < 4:
            for tr in active:
                if not tr.violator_faction_ids or tr.enforcement_wars >= 2:
                    continue
                vset = set(tr.violator_faction_ids)
                enforcers = [
                    world.factions[fid]
                    for fid in tr.signatory_faction_ids
                    if fid not in vset and fid in world.factions and world.factions[fid].alive
                ]
                rogues = [
                    world.factions[vid]
                    for vid in tr.violator_faction_ids
                    if vid in world.factions and world.factions[vid].alive
                ]
                if not enforcers or not rogues:
                    continue
                rogue = rogues[0]
                already_fighting = any(
                    w.active and (w.attacker_faction_id == rogue.id or w.defender_faction_id == rogue.id)
                    for w in world.wars.values()
                )
                if not already_fighting and rng.random() < 0.35:
                    leader = max(enforcers, key=lambda f: sum(s.population for s in world.faction_settlements(f.id)))
                    tr.enforcement_wars += 1
                    _append_hist(tr.history, f"Y{world.year}: {leader.name} launched Enforcement War vs Rogue {rogue.name}")
                    emit(
                        "COUNCIL_ENFORCEMENT_WAR",
                        8,
                        f"COALITION ENFORCEMENT WAR: Upholding the {tr.name}, {leader.name} marched to punish "
                        f"Pariah State {rogue.name} for defying the World Council!",
                        [cid for cid in (leader.ruler_id, rogue.ruler_id) if cid is not None],
                        leader.capital_settlement_id,
                    )
                    declare_war_fn(world, leader, rogue, "treaty_enforcement", rng, emit)
                    break

    # 4. Evaluate Global Crisis & Post-War Triggers for a New World Council
    if world.year < 40 or (world.year - world.last_council_year) < 15:
        return
    living_factions = world.living_factions()
    if len(living_factions) < 3:
        return

    active_types = {tr.treaty_type for tr in active}

    def _ready(ctype: str) -> bool:
        return ctype not in active_types and (world.year - world.last_council_by_type.get(ctype, -200)) >= 45

    candidates: list[tuple[int, str, str, int | None]] = []  # (priority, council_type, reason, target_fid)

    # Trigger 1: Anti-Lich Grand Coalition
    if _ready("ANTI_LICH_COALITION"):
        lich_facs = [
            f
            for f in living_factions
            if is_faction_lich_ruled(world, f)
            or any(s.is_necropolis or s.undead_ratio >= 0.45 for s in world.faction_settlements(f.id))
        ]
        if lich_facs:
            lf = max(lich_facs, key=lambda f: sum(s.population for s in world.faction_settlements(f.id)))
            candidates.append((100, "ANTI_LICH_COALITION", f"the rising Necropolis threat of {lf.name}", lf.id))

    # Trigger 2: Arcane Restraint Conclave (post-Spellplague or critical Weave instability)
    if _ready("ARCANE_RESTRAINT"):
        recent_plague = world.spellplague_until > 0 and (world.year - world.spellplague_until) <= 60
        if recent_plague or world.weave_stability < 58.0:
            reason = (
                "catastrophic aftermath of the Spellplague"
                if recent_plague
                else f"critical Weave instability ({world.weave_stability:.0f}/100)"
            )
            candidates.append((95, "ARCANE_RESTRAINT", reason, None))

    # Trigger 3: Anti-Fiend Crusade Conclave
    if _ready("ANTI_FIEND_CRUSADE"):
        active_rifts = sum(1 for r in world.abyssal_rifts.values() if r.active)
        pact_facs = [f for f in living_factions if f.has_infernal_pact]
        cult_cities = sum(1 for s in world.living_settlements() if s.is_apocalyptic_cult)
        if active_rifts >= 1 or len(pact_facs) >= 2 or cult_cities >= 2:
            tfid = pact_facs[0].id if pact_facs else None
            reason = (
                f"{active_rifts} open Abyssal Rift(s) threatening the continent"
                if active_rifts >= 1
                else f"spreading Infernal Pacts and cults ({len(pact_facs)} pacts, {cult_cities} cults)"
            )
            candidates.append((90, "ANTI_FIEND_CRUSADE", reason, tfid))

    # Trigger 4: Congress of Partition (after major bloody war or overextended empire)
    if _ready("CONGRESS_OF_PARTITION"):
        recent_big_wars = [
            w
            for w in world.wars.values()
            if not w.active and w.end_year is not None and (world.year - w.end_year) <= 12 and w.casualties >= 900
        ]
        overextended = [f for f in living_factions if len(world.faction_settlements(f.id)) >= 5]
        if recent_big_wars or overextended:
            reason = (
                f"the devastation of a {recent_big_wars[-1].casualties:,}-casualty continental war"
                if recent_big_wars
                else f"unchecked imperial expansion by {overextended[0].name}"
            )
            candidates.append((82, "CONGRESS_OF_PARTITION", reason, None))

    # Trigger 5: Maritime Anti-Pirate League
    if _ready("MARITIME_LEAGUE"):
        active_havens = sum(1 for h in world.pirate_havens.values() if h.status in ("ACTIVE", "PRIVATEER"))
        if active_havens >= 2:
            candidates.append((74, "MARITIME_LEAGUE", f"{active_havens} active Pirate Havens choking sea lanes", None))

    # Trigger 6: Continental Trade Accord
    if _ready("CONTINENTAL_TRADE_ACCORD"):
        embargoes = sum(1 for rel in world.diplomacy.values() if rel.embargo)
        shocked = sum(1 for s in world.living_settlements() if s.trade_shock_years > 0)
        if embargoes >= 2 or shocked >= 3:
            candidates.append(
                (68, "CONTINENTAL_TRADE_ACCORD", f"continental supply shocks ({shocked} cities) and {embargoes} trade embargoes", None)
            )

    if not candidates:
        return

    # Pick highest-priority crisis summit and roll summoning chance (high for existential crises)
    candidates.sort(key=lambda x: -x[0])
    prio, ctype, reason, target_fid = candidates[0]
    summon_prob = 0.65 if prio >= 90 else (0.45 if prio >= 80 else 0.35)
    if rng.random() >= summon_prob:
        return

    convene_world_council(
        world,
        ctype,
        reason,
        rng,
        emit,
        target_faction_id=target_fid,
        declare_war_fn=declare_war_fn,
        spawn_char_fn=spawn_char_fn,
        create_faction_fn=create_faction_fn,
        max_active_settlements=max_active_settlements,
    )
