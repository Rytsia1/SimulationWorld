"""Urban Development: Hamlet -> Village -> Town -> City Progression & 5 Strategic Buildings."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Callable

from simworld.models import Biome, Character, Settlement, UrbanDistrict, World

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


def select_urban_layout_pattern(world: World, s: Settlement) -> str:
    """Step 5.5: Select urban spatial layout pattern from geography, landform, biome, culture & specialization."""
    tile = world.world_map.tile_at(s.x, s.y) if world.world_map is not None else None
    lf = (tile.landform.value if hasattr(tile.landform, "value") else str(tile.landform)) if tile is not None else "PLAIN"
    has_river = (tile.river_id is not None) if tile is not None else False
    is_delta = bool(tile.is_delta) if tile is not None else False

    if s.biome == Biome.UNDERGROUND:
        return "Subterranean Tiered Vault"
    if s.biome == Biome.COASTAL or is_delta:
        return "Coastal Crescent & Quays"
    if s.biome == Biome.FOREST:
        return "Sylvan Canopy Terraces" if s.race == "Elf" else "Cleared-Glade Timber Ring"
    if s.biome == Biome.VOLCANIC:
        return "Caldera Ring Bastion"
    if s.biome == Biome.TUNDRA:
        return "Hearth-Ring Palisade"
    if lf in ("MOUNTAIN", "PLATEAU", "HILL") or s.specialization == "FORTRESS_BASTION":
        return "Concentric Hill-Citadel"
    if has_river:
        return "River-Crossroads Grid"
    if s.specialization == "MAGICAL_RESEARCH":
        return "Radial Ley-Spire Plan"
    return "Radial Market Commons"


def generate_or_sync_urban_layout(world: World, s: Settlement) -> list[UrbanDistrict]:
    """
    Step 5.5: Generate and dynamically synchronize a settlement's structured UrbanDistrict list
    based on urban_tier (Hamlet -> City), population, culture/architecture, economy/specialization,
    geography, and constructed core buildings (s.buildings).
    """
    from simworld.civilizations import SPECIALIZATION_CATALOG

    s.urban_layout_pattern = select_urban_layout_pattern(world, s)
    arch = s.architecture_style or "Timber-Keep & Stone"
    if s.culture_id and s.culture_id in world.cultures:
        arch = world.cultures[s.culture_id].architecture_style
        s.architecture_style = arch

    spec = SPECIALIZATION_CATALOG.get(s.specialization)
    prev_damaged = {d.id: d.damaged for d in s.urban_districts}
    tier_idx = TIER_INDEX.get(s.urban_tier, 0)
    districts: list[UrbanDistrict] = []

    # 1. Core / Civic Hearth District (present in every settlement from Hamlet upward)
    core_buildings = ["Elders' Longhall" if s.government_type in ("Council of Elders", "Tribal Chieftaincy") else "Civic Commons Hall"]
    if s.biome == Biome.COASTAL:
        core_buildings.append("Tide-Watch Pier")
    elif s.biome == Biome.UNDERGROUND:
        core_buildings.append("Central Cavern Cistern")
    else:
        core_buildings.append("Well-Square & Hearth")
    if s.has_archive:
        core_buildings.append("Citadel Archive" if s.archive_level >= 3 else ("Great Library" if s.archive_level == 2 else "Scribal Hall"))

    districts.append(
        UrbanDistrict(
            id="core_hearth",
            name=f"{s.name} Old Quarter" if tier_idx >= 2 else f"{s.name} Hearth Commons",
            district_type="CORE",
            buildings=core_buildings,
            linked_core_building=None,
            population_share=0.35,
            architecture_style=arch,
            damaged=prev_damaged.get("core_hearth", False),
        )
    )

    # 2. Specialization Economic District (present at Village+ or populous Hamlets >= 110)
    if spec is not None and (tier_idx >= 1 or s.population >= 110):
        sp_buildings = list(spec.district_buildings[: 2 if tier_idx < 2 else 3])
        districts.append(
            UrbanDistrict(
                id=f"spec_{spec.id.lower()}",
                name=spec.district_name,
                district_type="SPECIALIZATION",
                buildings=sp_buildings,
                linked_core_building=None,
                population_share=0.25,
                architecture_style=arch,
                damaged=prev_damaged.get(f"spec_{spec.id.lower()}", False),
            )
        )

    # 3. Districts synced directly with core strategic buildings in s.buildings
    core_map: dict[str, tuple[str, str, str, list[str]]] = {
        "market": (
            "trade_market",
            "Grand Bazaar & Guild Exchange" if tier_idx >= 3 else "Market Square Quarter",
            "TRADE",
            ["Merchant Guildhall", "Weigh-House & Stalls", "Caravanserai"] if tier_idx >= 2 else ["Market Stalls", "Weigh-House"],
        ),
        "harbor": (
            "harbor_dockyards",
            "Imperial Dockyards & Quay" if tier_idx >= 3 else "Harborfront Ward",
            "HARBOR",
            ["Deep-Water Piers", "Lighthouse Tower", "Maritime Customhouse"] if tier_idx >= 2 else ["Timber Wharves", "Harbormaster Office"],
        ),
        "barracks": (
            "military_garrison",
            "Citadel Garrison Quarter" if tier_idx >= 3 else "Barracks & Watch Ward",
            "MILITARY",
            ["Stone Barracks", "Siege Armory", "Training Yard"] if tier_idx >= 2 else ["Guard Barracks", "Watchtower"],
        ),
        "temple": (
            "religious_precinct",
            "High Cathedral Precinct" if tier_idx >= 3 else "Temple & Shrine Quarter",
            "RELIGIOUS",
            ["Sanctuary Temple", "Cloister Gardens", "Reliquary Hall"] if tier_idx >= 2 else ["Neighborhood Temple", "Votive Shrines"],
        ),
        "academy": (
            "arcane_precinct",
            s.academy_name if s.academy_name else "Arcane Academy Quarter",
            "ARCANE",
            ["Arcane Collegium", "Ley-Line Observatory", "Alchemical Towers"] if tier_idx >= 2 else ["Scholars' Hall", "Scriptorium"],
        ),
    }
    for b_id in ALL_BUILDING_IDS:
        if b_id in s.buildings:
            did, dname, dtype, bldgs = core_map[b_id]
            districts.append(
                UrbanDistrict(
                    id=did,
                    name=dname,
                    district_type=dtype,
                    buildings=list(bldgs),
                    linked_core_building=b_id,
                    population_share=0.18,
                    architecture_style=arch,
                    damaged=prev_damaged.get(did, False),
                )
            )

    # 4. Tier-unlocked Residential / Citadel / Foreign Quarters as Towns and Cities grow
    if tier_idx >= 2:
        res_name = "Terraced Artisans' Ward" if s.biome in (Biome.UNDERGROUND, Biome.VOLCANIC) else "Artisans' & Craftsmen Quarter"
        districts.append(
            UrbanDistrict(
                id="artisans_residential",
                name=res_name,
                district_type="RESIDENTIAL",
                buildings=["Guild Workshops", "Row Tenements", "Bathhouse & Fountain"],
                linked_core_building=None,
                population_share=0.22,
                architecture_style=arch,
                damaged=prev_damaged.get("artisans_residential", False),
            )
        )
    if tier_idx >= 3:
        citadel_name = (
            "Merchant Senate Plaza"
            if s.government_type == "Merchant Oligarchy"
            else ("Conclave High Spires" if s.government_type == "Magocratic Conclave" else "High Citadel & Sovereign Ward")
        )
        cit_bldgs = ["Sovereign Keep", "Inner Curtain Wall", "Grand Council Hall"]
        if s.has_mythal:
            cit_bldgs.append(s.mythal_name or "Mythal Anchor Obelisk")
        districts.append(
            UrbanDistrict(
                id="high_citadel",
                name=citadel_name,
                district_type="CITADEL",
                buildings=cit_bldgs,
                linked_core_building=None,
                population_share=0.16,
                architecture_style=arch,
                damaged=prev_damaged.get("high_citadel", False),
            )
        )
        if s.cultural_diversity >= 0.15 or s.diaspora:
            districts.append(
                UrbanDistrict(
                    id="cosmopolitan_quarter",
                    name="Foreign & Diaspora Quarter",
                    district_type="RESIDENTIAL",
                    buildings=["Envoy Mansions", "Foreign Inns", "Polyglot Market"],
                    linked_core_building=None,
                    population_share=0.14,
                    architecture_style=arch,
                    damaged=prev_damaged.get("cosmopolitan_quarter", False),
                )
            )

    # Normalize population_share across districts to sum to 1.0
    total_w = sum(d.population_share for d in districts) or 1.0
    running = 0.0
    for idx, d in enumerate(districts):
        if idx == len(districts) - 1:
            d.population_share = round(max(0.01, 1.0 - running), 3)
        else:
            share = round(d.population_share / total_w, 3)
            d.population_share = share
            running += share

    s.urban_districts = districts
    return districts


def initialize_urban_state(world: World) -> None:
    """Initialize Year-0 urban tiers, defense bonuses, and initial UrbanLayouts."""
    for s in world.living_settlements():
        s.urban_tier = compute_initial_urban_tier(s.population)
        sync_settlement_urban_defense(s)
        generate_or_sync_urban_layout(world, s)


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
    generate_or_sync_urban_layout(world, s)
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
    from simworld.civilizations import SPECIALIZATION_CATALOG

    courage = ruler.trait("courage") if (ruler and ruler.alive) else 0.5
    cunning = ruler.trait("cunning") if (ruler and ruler.alive) else 0.5
    ambition = ruler.trait("ambition") if (ruler and ruler.alive) else 0.5
    empathy = ruler.trait("empathy") if (ruler and ruler.alive) else 0.5
    curiosity = ruler.trait("curiosity") if (ruler and ruler.alive) else 0.5

    sp_spec = SPECIALIZATION_CATALOG.get(s.specialization)
    spec_pull = 0.0
    if sp_spec is not None and b_id in sp_spec.preferred_buildings:
        idx = sp_spec.preferred_buildings.index(b_id)
        spec_pull = 0.45 if idx == 0 else (0.22 if idx == 1 else 0.10)

    if b_id == "harbor":
        return 1.35 + 0.4 * cunning + spec_pull + rng.uniform(0.0, 0.3)
    if b_id == "market":
        return 0.95 + 0.5 * cunning + 0.3 * empathy + spec_pull + rng.uniform(0.0, 0.3)
    if b_id == "barracks":
        danger = 0.55 if s.is_danger_zone else 0.0
        return 0.85 + 0.55 * courage + 0.35 * ambition + danger + spec_pull + rng.uniform(0.0, 0.3)
    if b_id == "temple":
        faith_pull = 0.45 if (s.faith_level >= 50.0 and not s.is_apocalyptic_cult) else 0.0
        return 0.80 + 0.55 * empathy + faith_pull + spec_pull + rng.uniform(0.0, 0.3)
    # academy
    ley_pull = 0.55 if s.ley_flux >= 0.35 else 0.0
    return 0.95 + 0.70 * curiosity + 0.25 * cunning + ley_pull + spec_pull + rng.uniform(0.0, 0.3)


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
    generate_or_sync_urban_layout(world, s)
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
    for d in s.urban_districts:
        if d.linked_core_building == victim:
            d.damaged = True
    sync_settlement_urban_defense(s)
    generate_or_sync_urban_layout(world, s)
    if s.urban_districts:
        s.urban_districts[0].damaged = True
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
            generate_or_sync_urban_layout(world, s)
        # Slowly repair damaged districts during peacetime recovery
        if any(d.damaged for d in s.urban_districts):
            for d in s.urban_districts:
                d.damaged = False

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
