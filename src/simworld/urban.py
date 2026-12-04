"""Urban Development: Hamlet -> Village -> Town -> City Progression & 5 Strategic Buildings."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Callable

from simworld.models import Biome, Character, Settlement, World

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]

TIER_ORDER: tuple[str, ...] = ("Hamlet", "Village", "Town", "City")
TIER_INDEX: dict[str, int] = {t: i for i, t in enumerate(TIER_ORDER)}

TIER_UPGRADE_POP: dict[str, int] = {
    "Village": 250,
    "Town": 900,
    "City": 3000,
}

# 55% hysteresis downgrade thresholds to prevent oscillation while enabling real urban decline
TIER_DOWNGRADE_POP: dict[str, int] = {
    "City": 1650,
    "Town": 495,
    "Village": 135,
}

TIER_BUILDING_SLOTS: dict[str, int] = {
    "Hamlet": 0,
    "Village": 2,
    "Town": 4,
    "City": 5,
}


@dataclass(frozen=True, slots=True)
class BuildingSpec:
    id: str
    label: str
    min_tier: str
    coastal_only: bool
    food_bonus: float
    defense_bonus: float
    military_bonus: float
    research_bonus: float
    description: str


BUILDING_CATALOG: dict[str, BuildingSpec] = {
    "market": BuildingSpec(
        id="market",
        label="Market",
        min_tier="Village",
        coastal_only=False,
        food_bonus=0.10,
        defense_bonus=0.0,
        military_bonus=0.0,
        research_bonus=0.0,
        description="+10% economy/food, accelerates Trade Routes & Merchant Guild presence",
    ),
    "harbor": BuildingSpec(
        id="harbor",
        label="Harbor",
        min_tier="Village",
        coastal_only=True,
        food_bonus=0.12,
        defense_bonus=0.2,
        military_bonus=0.0,
        research_bonus=0.0,
        description="+12% maritime trade/food & extended sea-lane reach (Coastal)",
    ),
    "barracks": BuildingSpec(
        id="barracks",
        label="Barracks",
        min_tier="Village",
        coastal_only=False,
        food_bonus=0.0,
        defense_bonus=1.2,
        military_bonus=0.10,
        research_bonus=0.0,
        description="+1.2 city defense & +10% faction military strength",
    ),
    "temple": BuildingSpec(
        id="temple",
        label="Temple",
        min_tier="Village",
        coastal_only=False,
        food_bonus=0.02,
        defense_bonus=0.2,
        military_bonus=0.0,
        research_bonus=0.0,
        description="Boosts Pantheon devotion/faith & resists Apocalyptic Cult outbreaks",
    ),
    "academy": BuildingSpec(
        id="academy",
        label="Academy",
        min_tier="Town",
        coastal_only=False,
        food_bonus=0.0,
        defense_bonus=0.0,
        military_bonus=0.0,
        research_bonus=0.18,
        description="+18% tech research speed & advances Arcane Mastery",
    ),
}

ALL_BUILDING_IDS: tuple[str, ...] = tuple(BUILDING_CATALOG.keys())


def compute_initial_urban_tier(population: int) -> str:
    if population >= TIER_UPGRADE_POP["City"]:
        return "City"
    if population >= TIER_UPGRADE_POP["Town"]:
        return "Town"
    if population >= TIER_UPGRADE_POP["Village"]:
        return "Village"
    return "Hamlet"


def sync_settlement_urban_defense(s: Settlement) -> None:
    """Sync Settlement.urban_defense_bonus from constructed buildings."""
    total = sum(BUILDING_CATALOG[b].defense_bonus for b in s.buildings if b in BUILDING_CATALOG)
    s.urban_defense_bonus = round(total, 2)
    if s.alive:
        from simworld.knowledge import recompute_settlement_derived_stats

        recompute_settlement_derived_stats(s)


def initialize_urban_state(world: World) -> None:
    """Initialize Year-0 urban tiers based on starting population."""
    for s in world.living_settlements():
        s.urban_tier = compute_initial_urban_tier(s.population)
        sync_settlement_urban_defense(s)


def evaluate_urban_tier_transition(
    world: World,
    s: Settlement,
    emit: EmitFn | None = None,
) -> str | None:
    """
    Evaluate Hamlet <-> Village <-> Town <-> City progression with hysteresis.
    Returns 'UPGRADED', 'DECLINED', or None.
    """
    if not s.alive:
        return None
    cur = s.urban_tier if s.urban_tier in TIER_INDEX else "Hamlet"
    cur_idx = TIER_INDEX[cur]
    new_idx = cur_idx

    # Check upward promotions
    while new_idx < len(TIER_ORDER) - 1:
        next_tier = TIER_ORDER[new_idx + 1]
        if s.population >= TIER_UPGRADE_POP[next_tier]:
            new_idx += 1
        else:
            break

    # Check downward urban decline (hysteresis)
    if new_idx == cur_idx:
        while new_idx > 0:
            cur_name = TIER_ORDER[new_idx]
            if s.population < TIER_DOWNGRADE_POP[cur_name]:
                new_idx -= 1
            else:
                break

    if new_idx == cur_idx:
        return None

    new_tier = TIER_ORDER[new_idx]
    s.urban_tier = new_tier
    if new_idx > cur_idx:
        if emit is not None and new_tier in ("Town", "City"):
            emit(
                "SETTLEMENT_UPGRADED",
                7 if new_tier == "City" else 5,
                f"URBAN GROWTH: {s.name} ({s.race}, pop {s.population:,}) grew from a {cur} into a thriving {new_tier}, "
                f"unlocking up to {TIER_BUILDING_SLOTS[new_tier]} urban districts!",
                [s.ruler_id] if s.ruler_id else [],
                s.id,
            )
        return "UPGRADED"

    if emit is not None and cur in ("Town", "City"):
        emit(
            "SETTLEMENT_DECLINED",
            6,
            f"URBAN DECLINE: Shrinking to {s.population:,} inhabitants, {s.name} declined from a {cur} to a {new_tier}.",
            [s.ruler_id] if s.ruler_id else [],
            s.id,
        )
    return "DECLINED"


def _score_building_choice(s: Settlement, ruler: Character | None, b_id: str, rng: random.Random) -> float:
    courage = ruler.trait("courage") if (ruler and ruler.alive) else 0.5
    cunning = ruler.trait("cunning") if (ruler and ruler.alive) else 0.5
    ambition = ruler.trait("ambition") if (ruler and ruler.alive) else 0.5
    empathy = ruler.trait("empathy") if (ruler and ruler.alive) else 0.5
    curiosity = ruler.trait("curiosity") if (ruler and ruler.alive) else 0.5

    if b_id == "harbor":
        return 1.35 + 0.4 * cunning + rng.uniform(0.0, 0.3)
    if b_id == "market":
        return 0.95 + 0.5 * cunning + 0.3 * empathy + rng.uniform(0.0, 0.3)
    if b_id == "barracks":
        danger = 0.55 if s.is_danger_zone else 0.0
        return 0.85 + 0.55 * courage + 0.35 * ambition + danger + rng.uniform(0.0, 0.3)
    if b_id == "temple":
        faith_pull = 0.45 if (s.faith_level >= 50.0 and not s.is_apocalyptic_cult) else 0.0
        return 0.80 + 0.55 * empathy + faith_pull + rng.uniform(0.0, 0.3)
    # academy
    ley_pull = 0.55 if s.ley_flux >= 0.35 else 0.0
    return 0.95 + 0.70 * curiosity + 0.25 * cunning + ley_pull + rng.uniform(0.0, 0.3)


def construct_building(
    world: World,
    s: Settlement,
    b_id: str,
    emit: EmitFn | None = None,
) -> bool:
    """Construct an unlocked urban building in settlement s and sync cross-system effects."""
    spec = BUILDING_CATALOG.get(b_id)
    if spec is None or not s.alive or b_id in s.buildings:
        return False
    if spec.coastal_only and s.biome != Biome.COASTAL:
        return False
    if TIER_INDEX.get(s.urban_tier, 0) < TIER_INDEX[spec.min_tier]:
        return False

    s.buildings.add(b_id)
    if b_id == "academy":
        s.has_academy = True
        if not s.academy_name:
            s.academy_name = f"Grand Academy of {s.name}"
        s.arcane_level = round(min(10.0, s.arcane_level + 0.40), 2)
    elif b_id == "temple":
        s.faith_level = round(min(100.0, s.faith_level + 10.0), 1)
        s.faith_devotion = round(min(1.0, s.faith_devotion + 0.08), 3)

    sync_settlement_urban_defense(s)
    if emit is not None:
        emit(
            "BUILDING_CONSTRUCTED",
            6 if b_id in ("academy", "harbor") else 5,
            f"URBAN DISTRICT BUILT: {s.urban_tier} of {s.name} ({s.race}) constructed a {spec.label} "
            f"({spec.description}).",
            [s.ruler_id] if s.ruler_id else [],
            s.id,
        )
    return True


def damage_buildings_on_sack(
    world: World,
    s: Settlement,
    cause: str,
    rng: random.Random,
    emit: EmitFn,
) -> str | None:
    """When a city is sacked, raiders may burn or collapse one urban building."""
    if not s.alive or not s.buildings or rng.random() > 0.38:
        return None
    victim = rng.choice(sorted(s.buildings))
    s.buildings.discard(victim)
    if victim == "academy":
        s.has_academy = False
    sync_settlement_urban_defense(s)
    spec = BUILDING_CATALOG[victim]
    emit(
        "BUILDING_DESTROYED",
        6,
        f"DISTRICT RAZED: The {spec.label} of {s.name} was destroyed during {cause}.",
        [s.ruler_id] if s.ruler_id else [],
        s.id,
    )
    return victim


def update_urban_development_5y(world: World, rng: random.Random, emit: EmitFn) -> None:
    """Every 5 years: update Hamlet->Village->Town->City tiers, construct unlocked buildings & apply upkeep."""
    if world.year % 5 != 0:
        return

    for s in sorted(world.living_settlements(), key=lambda st: st.id):
        # Sync academy flag if magic.py founded a Magical Academy
        if s.has_academy and "academy" not in s.buildings:
            s.buildings.add("academy")

        evaluate_urban_tier_transition(world, s, emit=emit)

        # Temple ongoing spiritual stability & Academy minor arcane growth
        if "temple" in s.buildings and not s.is_apocalyptic_cult:
            s.faith_devotion = round(min(1.0, s.faith_devotion + 0.025), 3)
            s.faith_level = round(min(100.0, s.faith_level + 2.0), 1)

        slots = TIER_BUILDING_SLOTS.get(s.urban_tier, 0)
        if len(s.buildings) >= slots:
            continue

        # Require reasonable food stability before undertaking major civic construction
        food_ratio = s.food / max(s.population, 1)
        if food_ratio < 0.85 or rng.random() > 0.22:
            continue

        cur_idx = TIER_INDEX.get(s.urban_tier, 0)
        eligible = [
            b_id
            for b_id in ALL_BUILDING_IDS
            if b_id not in s.buildings
            and cur_idx >= TIER_INDEX[BUILDING_CATALOG[b_id].min_tier]
            and (not BUILDING_CATALOG[b_id].coastal_only or s.biome == Biome.COASTAL)
        ]
        if not eligible:
            continue

        ruler = world.characters.get(s.ruler_id) if s.ruler_id else None
        chosen = max(eligible, key=lambda bid: _score_building_choice(s, ruler, bid, rng))
        construct_building(world, s, chosen, emit=emit)


# ------------------------------------------------------------------
# Fast O(1) Cross-System Urban Bonus Helpers
# ------------------------------------------------------------------
def get_settlement_urban_food_bonus(s: Settlement) -> float:
    bonus = 0.0
    if "market" in s.buildings:
        bonus += 0.10
    if "harbor" in s.buildings:
        bonus += 0.12
    if "temple" in s.buildings:
        bonus += 0.02
    return round(bonus, 3)


def get_settlement_urban_research_bonus(s: Settlement) -> float:
    return 0.18 if "academy" in s.buildings else 0.0


def get_faction_urban_military_bonus(world: World, faction_id: int) -> float:
    towns = world.faction_settlements(faction_id)
    if not towns:
        return 0.0
    barracks_cnt = sum(1 for st in towns if "barracks" in st.buildings)
    if barracks_cnt == 0:
        return 0.0
    return round(min(0.20, 0.10 * (barracks_cnt / len(towns)) + 0.04), 3)
