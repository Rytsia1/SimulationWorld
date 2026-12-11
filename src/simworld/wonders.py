"""Great Wonders & Multi-Generation Megaprojects.

Pure-Python, deterministic 5-year tick subsystem wiring into:
  - urban.py & knowledge.py (permanent defense, research, food & archive protection bonuses)
  - warfare.py (siege targeting priority, wonder_plunder / wonder_rivalry Casus Belli,
    capture -> DAMAGED -> repair, or razing -> permanent restorable Wonder Ruin)
  - corsairs.py (Colossus Harbor pirate suppression, Underdark Mithril Vault mercenary solvency)
  - ambitions.py & politics/nobility (ruler traits/ambitions drive speed, unrest, sabotage & prestige)
"""

from __future__ import annotations

import math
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
    GreatWonder,
    Settlement,
    World,
)
from simworld.urban import TIER_INDEX
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]


@dataclass(frozen=True, slots=True)
class WonderSpec:
    id: str
    label: str
    category: str  # SACRED, ARCANE, MARITIME, NATURE, FORTRESS, KNOWLEDGE, MARTIAL, FORBIDDEN
    base_years: int
    min_tier: str
    min_pop: int
    defense_bonus: float
    military_bonus: float
    anti_fiend_bonus: float
    research_bonus: float
    food_bonus: float
    prestige_reward: float
    is_forbidden: bool
    bonus_summary: str


WONDER_CATALOG: dict[str, WonderSpec] = {
    "grand_cathedral": WonderSpec(
        id="grand_cathedral",
        label="Grand Cathedral",
        category="SACRED",
        base_years=40,
        min_tier="Town",
        min_pop=650,
        defense_bonus=1.5,
        military_bonus=0.05,
        anti_fiend_bonus=0.14,
        research_bonus=0.0,
        food_bonus=0.06,
        prestige_reward=32.0,
        is_forbidden=False,
        bonus_summary="+1.5 defense, +14% anti-fiend military, resists cults, +32 House prestige",
    ),
    "arcane_spire": WonderSpec(
        id="arcane_spire",
        label="Arcane Spire",
        category="ARCANE",
        base_years=45,
        min_tier="Town",
        min_pop=650,
        defense_bonus=1.0,
        military_bonus=0.12,
        anti_fiend_bonus=0.0,
        research_bonus=0.28,
        food_bonus=0.0,
        prestige_reward=30.0,
        is_forbidden=False,
        bonus_summary="+28% research & arcane speed, +12% arcane military, +1.0 defense",
    ),
    "colossus_harbor": WonderSpec(
        id="colossus_harbor",
        label="Colossus Harbor",
        category="MARITIME",
        base_years=38,
        min_tier="Town",
        min_pop=650,
        defense_bonus=1.0,
        military_bonus=0.06,
        anti_fiend_bonus=0.0,
        research_bonus=0.05,
        food_bonus=0.22,
        prestige_reward=28.0,
        is_forbidden=False,
        bonus_summary="+22% maritime economy/food, -60% nearby pirate risk, +1.0 defense",
    ),
    "world_tree_bastion": WonderSpec(
        id="world_tree_bastion",
        label="World-Tree Bastion",
        category="NATURE",
        base_years=50,
        min_tier="Town",
        min_pop=700,
        defense_bonus=2.2,
        military_bonus=0.08,
        anti_fiend_bonus=0.05,
        research_bonus=0.08,
        food_bonus=0.20,
        prestige_reward=34.0,
        is_forbidden=False,
        bonus_summary="+2.2 defense, +20% food/pop resilience, accelerates eco-zone recovery",
    ),
    "obsidian_citadel": WonderSpec(
        id="obsidian_citadel",
        label="Obsidian Citadel",
        category="FORTRESS",
        base_years=45,
        min_tier="Town",
        min_pop=650,
        defense_bonus=2.8,
        military_bonus=0.14,
        anti_fiend_bonus=0.0,
        research_bonus=0.0,
        food_bonus=0.0,
        prestige_reward=30.0,
        is_forbidden=False,
        bonus_summary="+2.8 fortress defense, +14% military, -50% siege gate-betrayal chance",
    ),
    "sun_forge_foundry": WonderSpec(
        id="sun_forge_foundry",
        label="Sun-Forge Foundry",
        category="MARTIAL",
        base_years=42,
        min_tier="Town",
        min_pop=650,
        defense_bonus=0.8,
        military_bonus=0.18,
        anti_fiend_bonus=0.06,
        research_bonus=0.15,
        food_bonus=0.0,
        prestige_reward=28.0,
        is_forbidden=False,
        bonus_summary="+18% faction military strength, +15% tech speed, +0.8 defense",
    ),
    "imperial_great_library": WonderSpec(
        id="imperial_great_library",
        label="Imperial Great Library",
        category="KNOWLEDGE",
        base_years=45,
        min_tier="Town",
        min_pop=700,
        defense_bonus=0.6,
        military_bonus=0.0,
        anti_fiend_bonus=0.0,
        research_bonus=0.26,
        food_bonus=0.04,
        prestige_reward=30.0,
        is_forbidden=False,
        bonus_summary="+26% research speed, -65% Archive burn chance on sack, +30 prestige",
    ),
    "celestial_observatory": WonderSpec(
        id="celestial_observatory",
        label="Celestial Observatory",
        category="ARCANE",
        base_years=38,
        min_tier="Town",
        min_pop=650,
        defense_bonus=0.6,
        military_bonus=0.05,
        anti_fiend_bonus=0.06,
        research_bonus=0.20,
        food_bonus=0.06,
        prestige_reward=28.0,
        is_forbidden=False,
        bonus_summary="+20% research speed, astral navigation & +6% anti-fiend vigilance",
    ),
    "underdark_mithril_vault": WonderSpec(
        id="underdark_mithril_vault",
        label="Underdark Mithril Vault",
        category="FORTRESS",
        base_years=48,
        min_tier="Town",
        min_pop=650,
        defense_bonus=2.4,
        military_bonus=0.10,
        anti_fiend_bonus=0.0,
        research_bonus=0.06,
        food_bonus=0.20,
        prestige_reward=32.0,
        is_forbidden=False,
        bonus_summary="+2.4 vault defense, +20% wealth/food, shields realm from mercenary bankruptcy",
    ),
    "dragon_bone_colosseum": WonderSpec(
        id="dragon_bone_colosseum",
        label="Dragon-Bone Colosseum",
        category="MARTIAL",
        base_years=35,
        min_tier="Town",
        min_pop=650,
        defense_bonus=0.8,
        military_bonus=0.16,
        anti_fiend_bonus=0.04,
        research_bonus=0.0,
        food_bonus=0.05,
        prestige_reward=30.0,
        is_forbidden=False,
        bonus_summary="+16% military strength, +30 House prestige, elevates martial rulers",
    ),
    "necropolis_ziggurat": WonderSpec(
        id="necropolis_ziggurat",
        label="Necropolis Ziggurat",
        category="FORBIDDEN",
        base_years=45,
        min_tier="Town",
        min_pop=500,
        defense_bonus=2.0,
        military_bonus=0.22,
        anti_fiend_bonus=0.0,
        research_bonus=0.12,
        food_bonus=0.0,
        prestige_reward=26.0,
        is_forbidden=True,
        bonus_summary="Forbidden: +22% undead military, +2.0 defense, boosts battlefield necromancy",
    ),
    "infernal_gate_monolith": WonderSpec(
        id="infernal_gate_monolith",
        label="Infernal Gate Monolith",
        category="FORBIDDEN",
        base_years=42,
        min_tier="Town",
        min_pop=500,
        defense_bonus=1.8,
        military_bonus=0.25,
        anti_fiend_bonus=0.0,
        research_bonus=0.10,
        food_bonus=0.0,
        prestige_reward=26.0,
        is_forbidden=True,
        bonus_summary="Planar Forbidden: +25% infernal military, +1.8 defense, provokes crusades",
    ),
}

ALL_WONDER_IDS: tuple[str, ...] = tuple(WONDER_CATALOG.keys())
STAGE_LABELS: dict[int, str] = {1: "Foundation", 2: "Rising Structure", 3: "Capstone"}


def _append_hist(lst: list[str], entry: str) -> None:
    lst.append(entry)
    if len(lst) > 8:
        del lst[:-8]


def _append_builder(wonder: GreatWonder, label: str) -> None:
    if not label:
        return
    if not wonder.builders or wonder.builders[-1] != label:
        if wonder.builders:
            wonder.generations_span += 1
        wonder.builders.append(label)
        if len(wonder.builders) > 8:
            del wonder.builders[:-8]


# ------------------------------------------------------------------
# 1. Fast O(1) Cache Layer (preserves 10,000-year < 45s budget)
# ------------------------------------------------------------------
def invalidate_wonder_cache(world: World) -> None:
    world.__dict__["_wonders_cache_dirty"] = True


def _ensure_cache(world: World) -> dict[str, object]:
    d = world.__dict__
    if not d.get("_wonders_cache_dirty", True) and "_wonders_cache" in d:
        return d["_wonders_cache"]  # type: ignore[return-value]

    by_sid: dict[int, GreatWonder] = {}
    fac_mil: dict[int, list[float]] = {}  # fid -> [base_mil, anti_fiend_mil]
    fac_targets: dict[int, set[int]] = {}
    fac_bankruptcy_shield: set[int] = set()
    colossus_coords: list[tuple[float, float]] = []
    active_builds: list[GreatWonder] = []
    damaged_list: list[GreatWonder] = []
    ruined_list: list[GreatWonder] = []
    active_by_arch: dict[str, list[GreatWonder]] = {}

    # Priority order when picking display wonder per settlement: COMPLETED > DAMAGED > UNDER_CONSTRUCTION
    rank = {"COMPLETED": 3, "DAMAGED": 2, "UNDER_CONSTRUCTION": 1}

    for w in world.great_wonders.values():
        st = w.status
        if st in rank:
            prev = by_sid.get(w.settlement_id)
            if prev is None or rank[st] > rank.get(prev.status, 0):
                by_sid[w.settlement_id] = w
            fac_targets.setdefault(w.faction_id, set()).add(w.settlement_id)

        if st == "UNDER_CONSTRUCTION":
            active_builds.append(w)
            active_by_arch.setdefault(w.archetype_id, []).append(w)
        elif st == "DAMAGED":
            damaged_list.append(w)
        elif st == "RUINED":
            ruined_list.append(w)

        if st in ("COMPLETED", "DAMAGED"):
            spec = WONDER_CATALOG.get(w.archetype_id)
            if spec is not None:
                mult = 1.0 if st == "COMPLETED" else 0.5
                slot = fac_mil.get(w.faction_id)
                if slot is None:
                    slot = [0.0, 0.0]
                    fac_mil[w.faction_id] = slot
                slot[0] += spec.military_bonus * mult
                slot[1] += spec.anti_fiend_bonus * mult
                if w.archetype_id == "colossus_harbor":
                    colossus_coords.append((w.x, w.y))
                elif w.archetype_id == "underdark_mithril_vault" and st == "COMPLETED":
                    fac_bankruptcy_shield.add(w.faction_id)

    cache: dict[str, object] = {
        "by_sid": by_sid,
        "fac_mil": fac_mil,
        "fac_targets": fac_targets,
        "fac_bankruptcy_shield": fac_bankruptcy_shield,
        "colossus_coords": colossus_coords,
        "active_builds": active_builds,
        "damaged_list": damaged_list,
        "ruined_list": ruined_list,
        "active_by_arch": active_by_arch,
    }
    d["_wonders_cache"] = cache
    d["_wonders_cache_dirty"] = False
    return cache


def get_city_wonder(world: World, settlement_id: int) -> GreatWonder | None:
    if not world.great_wonders:
        return None
    by_sid: dict[int, GreatWonder] = _ensure_cache(world)["by_sid"]  # type: ignore[assignment]
    return by_sid.get(settlement_id)


def sync_settlement_wonder_defense(world: World, s: Settlement) -> None:
    """Sync Settlement.wonder_defense_bonus from any COMPLETED (100%) or DAMAGED (50%) Great Wonder."""
    w = get_city_wonder(world, s.id)
    bonus = 0.0
    if w is not None and w.status in ("COMPLETED", "DAMAGED"):
        spec = WONDER_CATALOG.get(w.archetype_id)
        if spec is not None:
            bonus = spec.defense_bonus * (1.0 if w.status == "COMPLETED" else 0.5)
    s.wonder_defense_bonus = round(bonus, 2)
    if s.alive:
        from simworld.knowledge import recompute_settlement_derived_stats

        recompute_settlement_derived_stats(s)


def get_faction_wonder_military_bonus(world: World, faction_id: int, vs_fiend: bool = False) -> float:
    if not world.great_wonders:
        return 0.0
    fac_mil: dict[int, list[float]] = _ensure_cache(world)["fac_mil"]  # type: ignore[assignment]
    slot = fac_mil.get(faction_id)
    if slot is None:
        return 0.0
    total = slot[0] + (slot[1] if vs_fiend else 0.0)
    return min(0.45, total)


def get_settlement_wonder_food_bonus(world: World, settlement_id: int) -> float:
    w = get_city_wonder(world, settlement_id)
    if w is None or w.status not in ("COMPLETED", "DAMAGED"):
        return 0.0
    spec = WONDER_CATALOG.get(w.archetype_id)
    if spec is None:
        return 0.0
    return spec.food_bonus * (1.0 if w.status == "COMPLETED" else 0.5)


def get_settlement_wonder_research_bonus(world: World, settlement_id: int) -> float:
    w = get_city_wonder(world, settlement_id)
    if w is None or w.status not in ("COMPLETED", "DAMAGED"):
        return 0.0
    spec = WONDER_CATALOG.get(w.archetype_id)
    if spec is None:
        return 0.0
    return spec.research_bonus * (1.0 if w.status == "COMPLETED" else 0.5)


def get_settlement_wonder_archive_protection(world: World, settlement_id: int) -> float:
    """Imperial Great Library reduces archive burn probability by 65% (35% when damaged)."""
    w = get_city_wonder(world, settlement_id)
    if w is None or w.archetype_id != "imperial_great_library":
        return 0.0
    if w.status == "COMPLETED":
        return 0.65
    if w.status == "DAMAGED":
        return 0.35
    return 0.0


def get_settlement_wonder_sabotage_resistance(world: World, settlement_id: int) -> float:
    """Obsidian Citadel cuts siege gate-betrayal odds in half (25% when damaged)."""
    w = get_city_wonder(world, settlement_id)
    if w is None or w.archetype_id != "obsidian_citadel":
        return 0.0
    if w.status == "COMPLETED":
        return 0.50
    if w.status == "DAMAGED":
        return 0.25
    return 0.0


def get_wonder_pirate_reduction(world: World, x: float, y: float) -> float:
    """Colossus Harbor suppresses pirate sea risk by 60% within 22 tiles."""
    if not world.great_wonders:
        return 0.0
    coords: list[tuple[float, float]] = _ensure_cache(world)["colossus_coords"]  # type: ignore[assignment]
    if not coords:
        return 0.0
    for wx, wy in coords:
        dx = x - wx
        dy = y - wy
        if dx * dx + dy * dy <= 484.0:
            return 0.60
    return 0.0


def has_faction_bankruptcy_shield(world: World, faction_id: int) -> bool:
    if not world.great_wonders:
        return False
    shielded: set[int] = _ensure_cache(world)["fac_bankruptcy_shield"]  # type: ignore[assignment]
    return faction_id in shielded


def get_faction_wonder_target_sids(world: World, faction_id: int) -> set[int]:
    if not world.great_wonders:
        return set()
    targets: dict[int, set[int]] = _ensure_cache(world)["fac_targets"]  # type: ignore[assignment]
    return targets.get(faction_id, set())


def get_wonder_race_rivals(world: World, faction_id: int) -> set[int]:
    """Return rival faction IDs currently racing for the exact same Wonder archetype."""
    if not world.great_wonders:
        return set()
    active_by_arch: dict[str, list[GreatWonder]] = _ensure_cache(world)["active_by_arch"]  # type: ignore[assignment]
    rivals: set[int] = set()
    for wlist in active_by_arch.values():
        if len(wlist) < 2:
            continue
        fids = {w.faction_id for w in wlist}
        if faction_id in fids:
            rivals.update(fids - {faction_id})
    return rivals


def get_settlement_wonder_for_snapshot(world: World, settlement_id: int) -> tuple[str | None, str | None, str | None, float]:
    w = get_city_wonder(world, settlement_id)
    if w is None:
        return None, None, None, 0.0
    return w.name, w.archetype_id, w.status, round(w.progress, 1)


# ------------------------------------------------------------------
# 2. Prerequisite & Archetype Scoring
# ------------------------------------------------------------------
def _archetype_eligible(world: World, s: Settlement, f: Faction, aid: str) -> bool:
    spec = WONDER_CATALOG.get(aid)
    if spec is None or not s.alive or not f.alive:
        return False
    if aid in world.completed_wonder_archetypes:
        return False
    if s.population < spec.min_pop:
        return False
    if TIER_INDEX.get(s.urban_tier, 0) < TIER_INDEX.get(spec.min_tier, 2):
        return False

    if aid == "grand_cathedral":
        return "temple" in s.buildings and s.faith_level >= 52.0 and not s.is_apocalyptic_cult and not f.has_infernal_pact
    if aid == "arcane_spire":
        return "academy" in s.buildings and (s.ley_flux >= 0.28 or s.arcane_level >= 2.2)
    if aid == "colossus_harbor":
        return s.biome == Biome.COASTAL and "harbor" in s.buildings
    if aid == "world_tree_bastion":
        return s.biome == Biome.FOREST and not s.is_necropolis and not f.has_infernal_pact
    if aid == "obsidian_citadel":
        tile = world.world_map.tile_at(s.x, s.y) if world.world_map is not None else None
        lf = (tile.landform.value if hasattr(tile.landform, "value") else str(tile.landform)) if tile is not None else ""
        return (
            "barracks" in s.buildings
            and (s.biome in (Biome.VOLCANIC, Biome.TUNDRA) or lf in ("MOUNTAIN", "PLATEAU", "HILL") or s.specialization == "FORTRESS_BASTION")
        )
    if aid == "sun_forge_foundry":
        return "barracks" in s.buildings and ("ironworking" in s.known_techs or "runic_metallurgy" in s.known_techs or s.tech_level >= 2.5)
    if aid == "imperial_great_library":
        return s.has_archive and s.archive_level >= 2 and "academy" in s.buildings
    if aid == "celestial_observatory":
        return s.tech_level >= 2.4 and ("academy" in s.buildings or "temple" in s.buildings)
    if aid == "underdark_mithril_vault":
        return s.biome == Biome.UNDERGROUND or s.race in ("Dwarf", "Gnome") or s.subrace_id == "elf_dark"
    if aid == "dragon_bone_colosseum":
        return "barracks" in s.buildings and (
            f.ruling_house in world.dragonbond_houses
            or s.conflict_heat >= 2
            or f.tier in (FactionTier.KINGDOM, FactionTier.EMPIRE)
        )
    if aid == "necropolis_ziggurat":
        return is_faction_lich_ruled(world, f) or s.undead_ratio >= 0.25 or s.is_necropolis
    if aid == "infernal_gate_monolith":
        return f.has_infernal_pact or s.has_infernal_pact or s.is_apocalyptic_cult
    return False


def _score_archetype_choice(
    world: World,
    s: Settlement,
    f: Faction,
    ruler: Character | None,
    aid: str,
    active_by_arch: dict[str, list[GreatWonder]],
    rng: random.Random,
) -> float:
    score = 1.0 + rng.uniform(0.0, 0.35)
    spec = WONDER_CATALOG[aid]
    traits = set(ruler.personality_traits) if (ruler and ruler.alive) else set()
    flaws = set(ruler.flaws) if (ruler and ruler.alive) else set()
    amb = ruler.ambition_id if (ruler and ruler.alive) else None

    if aid == "grand_cathedral" and ("zealous" in traits or amb == "DIVINE_HERALD"):
        score += 1.1
    elif aid == "arcane_spire" and (amb == "ARCANE_SUPREMACY" or s.arcane_level >= 4.0):
        score += 1.1
    elif aid == "colossus_harbor" and (amb == "HOARD_WEALTH" or amb == "WORLD_EXPLORER"):
        score += 1.0
    elif aid == "world_tree_bastion" and s.race == "Elf":
        score += 1.2
    elif aid == "obsidian_citadel" and ("stubborn" in traits or "paranoid" in traits):
        score += 0.9
    elif aid == "sun_forge_foundry" and (amb == "GRAND_CONQUEROR" or s.race == "Dwarf"):
        score += 0.95
    elif aid == "imperial_great_library" and (amb == "DYNASTIC_ARCHITECT" or s.archive_level >= 3):
        score += 1.0
    elif aid == "dragon_bone_colosseum" and (amb in ("DRAGON_SLAYER", "GRAND_CONQUEROR") or f.ruling_house in world.dragonbond_houses):
        score += 1.0
    elif spec.is_forbidden:
        score += 1.4  # Lich/Infernal realms strongly gravitate toward their signature forbidden monument

    if "GOD_COMPLEX" in flaws or "SUPERIORITY_COMPLEX" in flaws or amb == "DYNASTIC_ARCHITECT":
        score += 0.4

    # Contested Wonder Race pull: ambitious/arrogant/envious rulers may deliberately race a rival!
    if aid in active_by_arch:
        if "ambitious" in traits or "arrogant" in traits or "stubborn" in traits or "SUPERIORITY_COMPLEX" in flaws:
            score += 0.65
        else:
            score -= 0.45
    return score


def _make_wonder_name(spec: WonderSpec, s: Settlement) -> str:
    return f"{spec.label} of {s.name}"


def _ruler_label(world: World, s: Settlement) -> str:
    if s.ruler_id is None:
        return ""
    r = world.characters.get(s.ruler_id)
    if r is None:
        return ""
    return f"{r.name} of House {r.house}"


# ------------------------------------------------------------------
# 3. Core Lifecycle Operations (Start, Complete, Repair, Restore)
# ------------------------------------------------------------------
def start_great_wonder(
    world: World,
    s: Settlement,
    archetype_id: str,
    emit: EmitFn | None = None,
) -> GreatWonder | None:
    """Begin construction of a Great Wonder in settlement s."""
    spec = WONDER_CATALOG.get(archetype_id)
    f = world.factions.get(s.faction_id)
    if spec is None or f is None or not s.alive or not f.alive:
        return None
    if archetype_id in world.completed_wonder_archetypes:
        return None
    if get_city_wonder(world, s.id) is not None:
        return None

    wid = world.allocate_wonder_id()
    rlabel = _ruler_label(world, s)
    wname = _make_wonder_name(spec, s)
    w = GreatWonder(
        id=wid,
        archetype_id=archetype_id,
        name=wname,
        category=spec.category,
        settlement_id=s.id,
        settlement_name=s.name,
        faction_id=f.id,
        faction_name=f.name,
        founder_faction_id=f.id,
        founder_house=f.ruling_house,
        x=s.x,
        y=s.y,
        status="UNDER_CONSTRUCTION",
        stage=1,
        progress=0.0,
        started_year=world.year,
        generations_span=1,
        builders=[rlabel] if rlabel else [],
        prestige_value=spec.prestige_reward,
        bonus_summary=spec.bonus_summary,
        history=[f"Y{world.year}: Foundation laid in {s.name} by {rlabel or f.name}"],
    )
    world.great_wonders[wid] = w
    invalidate_wonder_cache(world)

    # Check if this enters a contested Wonder Race
    rivals = [
        ow.faction_name
        for ow in world.great_wonders.values()
        if ow.id != wid and ow.archetype_id == archetype_id and ow.status == "UNDER_CONSTRUCTION"
    ]
    race_note = f" — entering a prestige Wonder Race against {', '.join(rivals[:2])}!" if rivals else "."
    if emit is not None:
        emit(
            "WONDER_STARTED",
            6 if rivals else 5,
            f"MEGAPROJECT BEGUN: {f.name} ({rlabel or 'its council'}) broke ground on the {wname} "
            f"({spec.label}, est. ~{spec.base_years}y){race_note}",
            [s.ruler_id] if s.ruler_id else [],
            s.id,
        )
    return w


def complete_great_wonder(
    world: World,
    w: GreatWonder,
    emit: EmitFn | None = None,
    *,
    is_restoration: bool = False,
) -> None:
    """Complete (or restore) a Great Wonder, lock its Global Unique archetype, and abort rival races."""
    spec = WONDER_CATALOG[w.archetype_id]
    s = world.settlements.get(w.settlement_id)
    f = world.factions.get(w.faction_id)

    w.status = "COMPLETED"
    w.stage = 3
    w.progress = 100.0
    w.repair_progress = 100.0
    w.completed_year = world.year
    if is_restoration:
        w.times_restored += 1
        w.ruined_year = None
        w.ruined_by = None
        _append_hist(w.history, f"Y{world.year}: Restored to glory by {f.name if f else w.faction_name}")
    else:
        world.wonders_completed_total += 1
        _append_hist(
            w.history,
            f"Y{world.year}: Completed after {max(1, world.year - w.started_year)}y across {w.generations_span} generation(s)",
        )
    world.completed_wonder_archetypes.add(w.archetype_id)
    invalidate_wonder_cache(world)

    # Apply permanent defense & house prestige rewards
    if s is not None and s.alive:
        sync_settlement_wonder_defense(world, s)
        # Dragon-Bone Colosseum martial elevation for completing ruler (preserving D&D subclass invariant)
        if w.archetype_id == "dragon_bone_colosseum" and s.ruler_id:
            ruler = world.characters.get(s.ruler_id)
            if ruler and ruler.alive and ruler.level < 18:
                ruler.level += 1
                from simworld.abilities import ensure_subclass

                ensure_subclass(world, ruler)
    if f is not None:
        nh = world.noble_houses.get(f.ruling_house)
        if nh is not None:
            nh.prestige = round(nh.prestige + spec.prestige_reward, 1)

    # Forbidden Wonder diplomatic shockwave
    if spec.is_forbidden and f is not None:
        for other in world.living_factions():
            if other.id == f.id or other.has_infernal_pact or is_faction_lich_ruled(world, other):
                continue
            rel = get_or_create_relation(world, f.id, other.id)
            rel.score = clamp(rel.score - 22.0, -100.0, 100.0)
            rel.grudge += 12.0

    # Emit completion / restoration chronicle
    span_y = max(1, world.year - w.started_year)
    r_id = s.ruler_id if (s and s.ruler_id) else (f.ruler_id if f else None)
    if emit is not None:
        if is_restoration:
            emit(
                "WONDER_RESTORED",
                8,
                f"WONDER RESTORED: {f.name if f else w.faction_name} rebuilt the ancient {w.name} from ruin! "
                f"({spec.bonus_summary})",
                [r_id] if r_id else [],
                w.settlement_id,
            )
        else:
            emit(
                "WONDER_COMPLETED",
                9 if spec.is_forbidden or w.generations_span >= 3 else 8,
                f"GREAT WONDER COMPLETED: After {span_y} years and {w.generations_span} generation(s), "
                f"{f.name if f else w.faction_name} finished the {w.name}! ({spec.bonus_summary})",
                [r_id] if r_id else [],
                w.settlement_id,
            )

    # Global Unique Wonder Race Resolution: abort all rival projects building the same archetype!
    for other_w in world.great_wonders.values():
        if other_w.id == w.id:
            continue
        if other_w.archetype_id == w.archetype_id and other_w.status == "UNDER_CONSTRUCTION":
            other_w.status = "ABANDONED"
            _append_hist(
                other_w.history,
                f"Y{world.year}: Race lost to {w.name} ({w.faction_name}) at {other_w.progress:.0f}%",
            )
            if other_w.faction_id != w.faction_id:
                rel = get_or_create_relation(world, other_w.faction_id, w.faction_id)
                rel.score = clamp(rel.score - 20.0, -100.0, 100.0)
                rel.grudge += 25.0
            other_s = world.settlements.get(other_w.settlement_id)
            other_rid = other_s.ruler_id if (other_s and other_s.ruler_id) else None
            if emit is not None:
                emit(
                    "WONDER_RACE_LOST",
                    6,
                    f"WONDER RACE LOST: Beaten by {w.name}, {other_w.faction_name} halted the unfinished "
                    f"{other_w.name} at {other_w.progress:.0f}%, nursing bitter prestige rivalry.",
                    [other_rid] if other_rid else [],
                    other_w.settlement_id,
                )
    invalidate_wonder_cache(world)


# ------------------------------------------------------------------
# 4. 5-Year Simulation Tick
# ------------------------------------------------------------------
def _factions_at_war(world: World) -> set[int]:
    busy: set[int] = set()
    for war in world.wars.values():
        if war.active:
            busy.add(war.attacker_faction_id)
            busy.add(war.defender_faction_id)
            busy.update(war.attacker_allies)
            busy.update(war.defender_allies)
    return busy


def update_great_wonders_5y(
    world: World,
    rng: random.Random,
    emit: EmitFn,
) -> None:
    """Advance active megaprojects, unrest/sabotage, repairs, ruin restorations, and new starts every 5 years."""
    cache = _ensure_cache(world)
    active_builds: list[GreatWonder] = list(cache["active_builds"])  # type: ignore[arg-type]
    damaged_list: list[GreatWonder] = list(cache["damaged_list"])  # type: ignore[arg-type]
    ruined_list: list[GreatWonder] = list(cache["ruined_list"])  # type: ignore[arg-type]
    at_war = _factions_at_war(world)

    # --------------------------------------------------------------
    # A. Advance Active Constructions (and Restorations)
    # --------------------------------------------------------------
    active_by_arch: dict[str, list[GreatWonder]] = {}
    for w in active_builds:
        active_by_arch.setdefault(w.archetype_id, []).append(w)

    for w in sorted(active_builds, key=lambda x: x.id):
        if w.status != "UNDER_CONSTRUCTION":
            continue
        # Guard: if a rival already completed this archetype earlier in the same tick
        is_restore = w.times_restored > 0 or w.ruined_year is not None
        if not is_restore and w.archetype_id in world.completed_wonder_archetypes:
            w.status = "ABANDONED"
            invalidate_wonder_cache(world)
            continue

        s = world.settlements.get(w.settlement_id)
        f = world.factions.get(w.faction_id)
        if s is None or not s.alive or f is None or not f.alive or s.population < 180:
            w.status = "ABANDONED"
            _append_hist(w.history, f"Y{world.year}: Abandoned after settlement collapse")
            invalidate_wonder_cache(world)
            continue

        # Sync owner if settlement changed hands mid-construction
        if w.faction_id != s.faction_id:
            nf = world.factions.get(s.faction_id)
            if nf and nf.alive:
                w.faction_id = nf.id
                w.faction_name = nf.name
                f = nf
                invalidate_wonder_cache(world)

        spec = WONDER_CATALOG[w.archetype_id]
        ruler = world.characters.get(s.ruler_id) if s.ruler_id else None
        rlabel = _ruler_label(world, s)
        if rlabel:
            _append_builder(w, rlabel)

        # Base 5-year progress increment (restorations are 35% faster)
        eff_years = spec.base_years * (0.65 if is_restore else 1.0)
        base_step = (5.0 / max(15.0, eff_years)) * 100.0

        # Pop & Tech scaling
        pop_mult = clamp(0.75 + (s.population / 2200.0) * 0.45, 0.70, 1.35)
        tech_mult = 1.0 + min(0.30, s.tech_level * 0.04)

        # Ruler personality traits, flaws & ambition modifiers
        ruler_mult = 1.0
        traits = set(ruler.personality_traits) if (ruler and ruler.alive) else set()
        flaws = set(ruler.flaws) if (ruler and ruler.alive) else set()
        amb = ruler.ambition_id if (ruler and ruler.alive) else None
        if "diligent" in traits:
            ruler_mult += 0.20
        if "ambitious" in traits or "stubborn" in traits:
            ruler_mult += 0.12
        if amb == "DYNASTIC_ARCHITECT":
            ruler_mult += 0.25
        if "GOD_COMPLEX" in flaws or "SUPERIORITY_COMPLEX" in flaws:
            ruler_mult += 0.10
        if "lazy" in traits or "fickle" in traits:
            ruler_mult -= 0.20
        if "DECADENT" in flaws:
            ruler_mult -= 0.18
        if s.regent_name is not None:
            ruler_mult -= 0.18

        # Crisis / War / Famine drag
        war_drag = 0.55 if f.id in at_war else 1.0
        starving = s.food < s.population * 0.22
        shock_drag = 0.40 if (starving or s.trade_shock_years > 0) else 1.0

        # Upkeep drain on settlement surplus
        upkeep = min(s.food * 0.09, max(12.0, s.population * 0.035))
        s.food = max(0.0, s.food - upkeep)

        step = base_step * pop_mult * tech_mult * clamp(ruler_mult, 0.45, 1.65) * war_drag * shock_drag
        w.progress = min(100.0, round(w.progress + step, 1))

        # High-stakes disruption 1: Labor / Tax Unrest under harsh or strained conditions
        unrest_risk = 0.03
        if starving or s.trade_shock_years > 0:
            unrest_risk += 0.12
        if "callous" in traits or "sadistic" in traits or "greedy" in traits or "DECADENT" in flaws:
            unrest_risk += 0.09
        if w.progress < 96.0 and rng.random() < unrest_risk:
            loss = round(rng.uniform(4.0, 8.5), 1)
            w.progress = max(0.0, round(w.progress - loss, 1))
            s.population = max(120, int(s.population * 0.96))
            _append_hist(w.history, f"Y{world.year}: Tax & labor unrest stalled work (-{loss:.0f}%)")
            emit(
                "WONDER_UNREST",
                5,
                f"MEGAPROJECT UNREST: Crushing levies for the {w.name} sparked a workers' riot in {s.name}, "
                f"setting construction back by {loss:.0f}%.",
                [s.ruler_id] if s.ruler_id else [],
                s.id,
            )

        # High-stakes disruption 2: Rival Sabotage during contested Wonder Race or fierce rivalry
        same_arch_rivals = [
            ow for ow in active_by_arch.get(w.archetype_id, ()) if ow.id != w.id and ow.status == "UNDER_CONSTRUCTION"
        ]
        sabotage_risk = 0.14 if same_arch_rivals else (0.04 if f.id in at_war else 0.0)
        if w.progress >= 15.0 and w.progress < 96.0 and sabotage_risk > 0.0 and rng.random() < sabotage_risk:
            saboteur = rng.choice(same_arch_rivals).faction_name if same_arch_rivals else "hostile Shadow agents"
            if same_arch_rivals:
                rf = same_arch_rivals[0].faction_id
                rel = get_or_create_relation(world, f.id, rf)
                rel.score = clamp(rel.score - 12.0, -100.0, 100.0)
                rel.grudge += 10.0
            loss = round(rng.uniform(6.0, 13.0), 1)
            w.progress = max(0.0, round(w.progress - loss, 1))
            w.times_sabotaged += 1
            _append_hist(w.history, f"Y{world.year}: Sabotaged by {saboteur} (-{loss:.0f}%)")
            emit(
                "WONDER_SABOTAGED",
                6,
                f"WONDER SABOTAGED: Infiltrators linked to {saboteur} struck the scaffolding of {w.name} "
                f"in {s.name}, destroying {loss:.0f}% of construction progress!",
                [s.ruler_id] if s.ruler_id else [],
                s.id,
            )

        # Update 3-stage milestone transitions
        new_stage = 3 if w.progress >= 80.0 else (2 if w.progress >= 34.0 else 1)
        if new_stage > w.stage:
            w.stage = new_stage
            _append_hist(w.history, f"Y{world.year}: Entered Stage {new_stage} ({STAGE_LABELS[new_stage]})")

        if w.progress >= 100.0:
            complete_great_wonder(world, w, emit, is_restoration=is_restore)

    # --------------------------------------------------------------
    # B. Repair DAMAGED Wonders (10-15 years in peace)
    # --------------------------------------------------------------
    for w in sorted(damaged_list, key=lambda x: x.id):
        if w.status != "DAMAGED":
            continue
        s = world.settlements.get(w.settlement_id)
        f = world.factions.get(w.faction_id)
        if s is None or not s.alive or f is None or not f.alive:
            continue
        if f.id in at_war or s.food < s.population * 0.20:
            continue
        w.repair_progress = min(100.0, round(w.repair_progress + rng.uniform(35.0, 50.0), 1))
        if w.repair_progress >= 100.0:
            w.status = "COMPLETED"
            _append_hist(w.history, f"Y{world.year}: Fully repaired by {f.name}")
            invalidate_wonder_cache(world)
            sync_settlement_wonder_defense(world, s)
            emit(
                "WONDER_REPAIRED",
                6,
                f"WONDER REPAIRED: Artisans of {f.name} restored the war-scarred {w.name} in {s.name} to full splendor.",
                [s.ruler_id] if s.ruler_id else [],
                s.id,
            )

    # --------------------------------------------------------------
    # C. Restore RUINED Wonders if a thriving city holds the region
    # --------------------------------------------------------------
    # Re-read cache if mutations occurred
    cache = _ensure_cache(world)
    active_builds_now: list[GreatWonder] = cache["active_builds"]  # type: ignore[assignment]
    busy_builder_fids = {w.faction_id for w in active_builds_now}
    living_settlements = world.living_settlements()

    if ruined_list and len(active_builds_now) < 6:
        for rw in sorted(ruined_list, key=lambda x: x.id):
            if rw.status != "RUINED" or len(active_builds_now) >= 6:
                continue
            # Find a thriving city near the ruin (<= 5 tiles) without an existing Wonder
            best_host: Settlement | None = None
            best_d2 = 25.01
            for s in living_settlements:
                if s.population < 600 or TIER_INDEX.get(s.urban_tier, 0) < 2:
                    continue
                if s.faction_id in busy_builder_fids or s.faction_id in at_war:
                    continue
                if get_city_wonder(world, s.id) is not None:
                    continue
                d2 = (s.x - rw.x) ** 2 + (s.y - rw.y) ** 2
                if d2 < best_d2:
                    best_d2 = d2
                    best_host = s
            if best_host is not None and rng.random() < 0.14:
                nf = world.factions.get(best_host.faction_id)
                if nf and nf.alive:
                    rw.settlement_id = best_host.id
                    rw.settlement_name = best_host.name
                    rw.faction_id = nf.id
                    rw.faction_name = nf.name
                    rw.x = best_host.x
                    rw.y = best_host.y
                    rw.status = "UNDER_CONSTRUCTION"
                    rw.stage = 1
                    rw.progress = 10.0
                    rlabel = _ruler_label(world, best_host)
                    if rlabel:
                        _append_builder(rw, rlabel)
                    _append_hist(rw.history, f"Y{world.year}: Restoration begun by {nf.name} from {best_host.name}")
                    busy_builder_fids.add(nf.id)
                    active_builds_now.append(rw)
                    invalidate_wonder_cache(world)
                    emit(
                        "WONDER_STARTED",
                        6,
                        f"WONDER RESTORATION BEGUN: {nf.name} dispatched master masons from {best_host.name} "
                        f"to raise the ruined {rw.name} from the ashes!",
                        [best_host.ruler_id] if best_host.ruler_id else [],
                        best_host.id,
                    )

    # --------------------------------------------------------------
    # D. Initiate New Great Wonders (max 6 concurrent global builds)
    # --------------------------------------------------------------
    if len(active_builds_now) >= 6 or len(world.completed_wonder_archetypes) >= len(WONDER_CATALOG):
        return

    active_by_arch_now: dict[str, list[GreatWonder]] = _ensure_cache(world)["active_by_arch"]  # type: ignore[assignment]
    # Group largest eligible candidate city per faction
    best_city_by_fid: dict[int, Settlement] = {}
    for s in living_settlements:
        if s.population < 500 or TIER_INDEX.get(s.urban_tier, 0) < 2:
            continue
        if s.faction_id in busy_builder_fids or s.faction_id in at_war:
            continue
        if get_city_wonder(world, s.id) is not None:
            continue
        prev = best_city_by_fid.get(s.faction_id)
        if prev is None or s.population > prev.population:
            best_city_by_fid[s.faction_id] = s

    if not best_city_by_fid:
        return

    # Deterministic order by faction ID
    starts_this_tick = 0
    for fid in sorted(best_city_by_fid.keys()):
        if len(active_builds_now) + starts_this_tick >= 6 or starts_this_tick >= 2:
            break
        s = best_city_by_fid[fid]
        f = world.factions.get(fid)
        if f is None or not f.alive or f.is_planar:
            continue
        ruler = world.characters.get(s.ruler_id) if s.ruler_id else None
        traits = set(ruler.personality_traits) if (ruler and ruler.alive) else set()
        flaws = set(ruler.flaws) if (ruler and ruler.alive) else set()
        amb = ruler.ambition_id if (ruler and ruler.alive) else None

        # Motivation probability: kingdoms/empires and ambitious/architect rulers start more readily
        p_start = 0.08
        if f.tier == FactionTier.EMPIRE:
            p_start += 0.14
        elif f.tier == FactionTier.KINGDOM:
            p_start += 0.08
        elif s.urban_tier == "City":
            p_start += 0.07
        if amb == "DYNASTIC_ARCHITECT":
            p_start += 0.18
        if "ambitious" in traits or "GOD_COMPLEX" in flaws or "SUPERIORITY_COMPLEX" in flaws:
            p_start += 0.08
        if "content" in traits or "lazy" in traits:
            p_start -= 0.05

        if rng.random() >= clamp(p_start, 0.02, 0.45):
            continue

        # Collect eligible uncompleted archetypes (don't start an archetype that is currently a RUINED monument)
        ruined_archs = {rw.archetype_id for rw in world.great_wonders.values() if rw.status == "RUINED"}
        eligible = [
            aid
            for aid in ALL_WONDER_IDS
            if aid not in ruined_archs and _archetype_eligible(world, s, f, aid)
        ]
        if not eligible:
            continue

        best_aid = max(
            eligible,
            key=lambda a: _score_archetype_choice(world, s, f, ruler, a, active_by_arch_now, rng),
        )
        created = start_great_wonder(world, s, best_aid, emit)
        if created is not None:
            starts_this_tick += 1
            busy_builder_fids.add(fid)
            active_by_arch_now = _ensure_cache(world)["active_by_arch"]  # type: ignore[assignment]


# ------------------------------------------------------------------
# 5. Warfare Siege Capture, Damage & Wonder Razing Hooks
# ------------------------------------------------------------------
def handle_wonder_on_city_sack(
    world: World,
    city: Settlement,
    winner_faction: Faction,
    winner_cmd: Character | None,
    rng: random.Random,
    emit: EmitFn,
) -> None:
    """Resolve what happens to a city's Great Wonder when walls are breached and the city is sacked."""
    w = get_city_wonder(world, city.id)
    if w is None:
        return

    cmd_traits = set(winner_cmd.personality_traits) if (winner_cmd and winner_cmd.alive) else set()
    cmd_flaws = set(winner_cmd.flaws) if (winner_cmd and winner_cmd.alive) else set()
    spec = WONDER_CATALOG[w.archetype_id]

    raze_tendency = (
        winner_faction.is_planar
        or winner_faction.has_infernal_pact
        or "wrathful" in cmd_traits
        or "sadistic" in cmd_traits
        or "BLOODLUST" in cmd_flaws
        or (spec.is_forbidden and not winner_faction.has_infernal_pact and not is_faction_lich_ruled(world, winner_faction))
    )

    if w.status == "UNDER_CONSTRUCTION":
        if raze_tendency or rng.random() < 0.40:
            w.status = "ABANDONED"
            _append_hist(w.history, f"Y{world.year}: Construction smashed during sack by {winner_faction.name}")
            invalidate_wonder_cache(world)
            emit(
                "WONDER_SABOTAGED",
                7,
                f"MEGAPROJECT SMASHED: Invaders of {winner_faction.name} toppled the unfinished {w.name} "
                f"during the sack of {city.name}!",
                [winner_cmd.id] if winner_cmd else [],
                city.id,
            )
        else:
            w.progress = max(0.0, round(w.progress - 22.0, 1))
            w.faction_id = winner_faction.id
            w.faction_name = winner_faction.name
            _append_hist(w.history, f"Y{world.year}: Seized mid-construction by {winner_faction.name}")
            invalidate_wonder_cache(world)
        return

    if w.status in ("COMPLETED", "DAMAGED"):
        # Decide: Raze into permanent Wonder Ruin vs Capture in DAMAGED state
        raze_prob = 0.72 if raze_tendency else 0.12
        if city.population < 35 or rng.random() < raze_prob:
            w.status = "RUINED"
            w.ruined_year = world.year
            w.ruined_by = winner_faction.name
            w.repair_progress = 0.0
            world.wonders_razed_total += 1
            _append_hist(w.history, f"Y{world.year}: Razed into a Wonder Ruin by {winner_faction.name}")
            invalidate_wonder_cache(world)
            sync_settlement_wonder_defense(world, city)
            emit(
                "WONDER_RAZED",
                9,
                f"WONDER RAZED: In the sack of {city.name}, {winner_faction.name} shattered the {w.name}, "
                f"leaving a legendary Wonder Ruin upon the map!",
                [winner_cmd.id] if winner_cmd else [],
                city.id,
            )
            from simworld.landmarks import apply_extreme_terrain_mutation

            apply_extreme_terrain_mutation(
                world,
                "SHATTERED_MONUMENT",
                city.x,
                city.y,
                f"The razing of the Great Wonder {w.name} during the sack of {city.name} by {winner_faction.name} "
                f"left colossal stone ruins upon the land.",
                rng,
                emit,
                settlement_name=city.name,
                actor_ids=[winner_cmd.id] if winner_cmd else [],
                settlement_id=city.id,
            )
        else:
            prev_owner = w.faction_name
            w.faction_id = winner_faction.id
            w.faction_name = winner_faction.name
            w.status = "DAMAGED"
            w.repair_progress = 0.0
            w.times_captured += 1
            _append_hist(w.history, f"Y{world.year}: Captured (Damaged) by {winner_faction.name} from {prev_owner}")
            invalidate_wonder_cache(world)
            sync_settlement_wonder_defense(world, city)
            nh = world.noble_houses.get(winner_faction.ruling_house)
            if nh is not None:
                nh.prestige = round(nh.prestige + 12.0, 1)
            emit(
                "WONDER_CAPTURED",
                8,
                f"WONDER CAPTURED: {winner_faction.name} seized the {w.name} from {prev_owner} in the fall of "
                f"{city.name} (damaged in the siege; bonuses halved until repaired).",
                [winner_cmd.id] if winner_cmd else [],
                city.id,
            )


def handle_wonder_on_city_destroyed(
    world: World,
    city: Settlement,
    cause: str,
    emit: EmitFn,
) -> None:
    """Convert any COMPLETED/DAMAGED Great Wonder in a destroyed city into a permanent map Wonder Ruin."""
    w = get_city_wonder(world, city.id)
    if w is None:
        return
    if w.status == "UNDER_CONSTRUCTION":
        w.status = "ABANDONED"
        _append_hist(w.history, f"Y{world.year}: Abandoned when {city.name} fell ({cause})")
        invalidate_wonder_cache(world)
        return
    if w.status in ("COMPLETED", "DAMAGED"):
        w.status = "RUINED"
        w.ruined_year = world.year
        w.ruined_by = cause
        w.repair_progress = 0.0
        world.wonders_razed_total += 1
        _append_hist(w.history, f"Y{world.year}: Reduced to Wonder Ruin when {city.name} was destroyed ({cause})")
        invalidate_wonder_cache(world)
        emit(
            "WONDER_RAZED",
            9,
            f"WONDER RUINED: With the destruction of {city.name} ({cause}), the {w.name} collapsed into an "
            f"enduring Wonder Ruin!",
            [],
            city.id,
        )
        from simworld.landmarks import apply_extreme_terrain_mutation

        local_rng = random.Random((world.seed ^ (w.id * 7919) ^ (world.year * 17)) & 0xFFFFFFFF)
        apply_extreme_terrain_mutation(
            world,
            "SHATTERED_MONUMENT",
            city.x,
            city.y,
            f"The collapse of {w.name} amidst the fall of {city.name} ({cause}) carved enduring monumental ruins.",
            local_rng,
            emit,
            settlement_name=city.name,
            settlement_id=city.id,
        )
