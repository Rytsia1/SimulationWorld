"""Phase 5: Settlement Placement, 9-Pillar Identity, Specialization, 5-Polity Formation & Civilization Validation."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import math
import random
from typing import TYPE_CHECKING, Callable

from simworld.models import Biome, Faction, FactionTier, Settlement, World
from simworld.races import get_race_spec

if TYPE_CHECKING:
    from simworld.world_map import MapTile, WorldMap

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]


class SettlementSpecialization(str, Enum):
    TIMBER = "TIMBER"
    METALLURGY = "METALLURGY"
    MARITIME_TRADE = "MARITIME_TRADE"
    AGRICULTURE = "AGRICULTURE"
    MAGICAL_RESEARCH = "MAGICAL_RESEARCH"
    MINING = "MINING"
    FORTRESS_BASTION = "FORTRESS_BASTION"
    PASTORAL = "PASTORAL"


@dataclass(frozen=True, slots=True)
class PlacementScore:
    """Transparent 6-factor settlement placement score breakdown (0.0..1.0 per factor)."""

    water: float
    fertile_land: float
    resources: float
    trade_accessibility: float
    terrain: float
    defensive_advantage: float
    total: float

    def to_dict(self) -> dict[str, float]:
        return {
            "water": self.water,
            "fertile_land": self.fertile_land,
            "resources": self.resources,
            "trade_accessibility": self.trade_accessibility,
            "terrain": self.terrain,
            "defensive_advantage": self.defensive_advantage,
            "total": self.total,
        }


@dataclass(frozen=True, slots=True)
class SpecializationSpec:
    id: str
    label: str
    economy_type: str
    food_bonus: float
    defense_bonus: float
    military_bonus: float
    research_bonus: float
    arcane_bonus: float
    preferred_buildings: tuple[str, ...]
    name_prefixes: tuple[str, ...]
    name_suffixes: tuple[str, ...]
    district_name: str
    district_buildings: tuple[str, ...]


SPECIALIZATION_CATALOG: dict[str, SpecializationSpec] = {
    SettlementSpecialization.TIMBER.value: SpecializationSpec(
        id="TIMBER",
        label="Timber",
        economy_type="Sylvan Forestry & Timbercraft",
        food_bonus=0.03,
        defense_bonus=0.45,
        military_bonus=0.02,
        research_bonus=0.0,
        arcane_bonus=0.0,
        preferred_buildings=("market", "barracks", "temple"),
        name_prefixes=("Thorn", "Oak", "Briar", "Pine", "Sylvan", "Cedar", "Elder", "Bough"),
        name_suffixes=("haven", "wood", "mill", "glade", "hold", "clearing"),
        district_name="Sawmill & Timber Quarter",
        district_buildings=("Great Sawmill", "Carpenters' Guildhall", "Seasoning Yards"),
    ),
    SettlementSpecialization.METALLURGY.value: SpecializationSpec(
        id="METALLURGY",
        label="Metallurgy",
        economy_type="Metallurgical Foundry & Arms",
        food_bonus=0.0,
        defense_bonus=0.65,
        military_bonus=0.09,
        research_bonus=0.04,
        arcane_bonus=0.0,
        preferred_buildings=("barracks", "market", "academy"),
        name_prefixes=("Iron", "Anvil", "Forge", "Cinder", "Copper", "Steel", "Hammer", "Smelt"),
        name_suffixes=("hold", "forge", "hearth", "crucible", "spire", "keep"),
        district_name="Foundry & Smeltery Ward",
        district_buildings=("Blast Furnaces", "Master Smiths' Row", "Coal Bunkers"),
    ),
    SettlementSpecialization.MARITIME_TRADE.value: SpecializationSpec(
        id="MARITIME_TRADE",
        label="Maritime Trade",
        economy_type="Maritime Trade & Shipping",
        food_bonus=0.09,
        defense_bonus=0.20,
        military_bonus=0.02,
        research_bonus=0.03,
        arcane_bonus=0.0,
        preferred_buildings=("harbor", "market", "academy"),
        name_prefixes=("White", "Salt", "Tide", "Gilded", "Coral", "Drift", "Wave", "Beacon"),
        name_suffixes=("harbor", "port", "haven", "bay", "quay", "landing"),
        district_name="Dockyards & Customhouse Quarter",
        district_buildings=("Grand Wharf", "Customhouse Exchange", "Shipwright Drydocks"),
    ),
    SettlementSpecialization.AGRICULTURE.value: SpecializationSpec(
        id="AGRICULTURE",
        label="Agriculture",
        economy_type="Agrarian Breadbasket",
        food_bonus=0.14,
        defense_bonus=0.10,
        military_bonus=0.0,
        research_bonus=0.0,
        arcane_bonus=0.0,
        preferred_buildings=("market", "temple", "barracks"),
        name_prefixes=("Sun", "Amber", "Gold", "Meadow", "Wheat", "Green", "Harvest", "Clover"),
        name_suffixes=("mere", "vale", "stead", "field", "brook", "granary"),
        district_name="Granary & Millers' Commons",
        district_buildings=("Stone Granaries", "Watermill Row", "Harvest Market Square"),
    ),
    SettlementSpecialization.MAGICAL_RESEARCH.value: SpecializationSpec(
        id="MAGICAL_RESEARCH",
        label="Magical Research",
        economy_type="Arcane Scholarship & Enchantment",
        food_bonus=0.0,
        defense_bonus=0.35,
        military_bonus=0.04,
        research_bonus=0.10,
        arcane_bonus=0.18,
        preferred_buildings=("academy", "temple", "market"),
        name_prefixes=("Arcan", "Aether", "Star", "Rune", "Ley", "Astral", "Vesper", "Spell"),
        name_suffixes=("um", "spire", "sanctum", "vault", "reach", "watch"),
        district_name="Arcane Spire & Ley Precinct",
        district_buildings=("Ley Observatory", "Enchanters' Conclave", "Runic Scriptorium"),
    ),
    SettlementSpecialization.MINING.value: SpecializationSpec(
        id="MINING",
        label="Mining",
        economy_type="Deep-Delve Mining & Gemcraft",
        food_bonus=0.02,
        defense_bonus=0.55,
        military_bonus=0.05,
        research_bonus=0.03,
        arcane_bonus=0.02,
        preferred_buildings=("market", "barracks", "academy"),
        name_prefixes=("Deep", "Silver", "Gold", "Onyx", "Quarry", "Vein", "Basalt", "Delve"),
        name_suffixes=("delve", "vault", "shaft", "hall", "crag", "depths"),
        district_name="Deep-Shaft & Assay Ward",
        district_buildings=("Ore Hoistworks", "Assayers' Vault", "Gemcutters' Arcade"),
    ),
    SettlementSpecialization.FORTRESS_BASTION.value: SpecializationSpec(
        id="FORTRESS_BASTION",
        label="Fortress Bastion",
        economy_type="Frontier Garrison & Toll-Keep",
        food_bonus=0.0,
        defense_bonus=0.95,
        military_bonus=0.10,
        research_bonus=0.0,
        arcane_bonus=0.0,
        preferred_buildings=("barracks", "temple", "market"),
        name_prefixes=("Bastion", "Shield", "High", "Watch", "Crag", "Grim", "Stone", "Iron"),
        name_suffixes=("watch", "keep", "gate", "redoubt", "citadel", "bulwark"),
        district_name="Citadel Garrison & Armory Ward",
        district_buildings=("Curtain Wall Barbican", "Siege Armory", "Drilling Parade Grounds"),
    ),
    SettlementSpecialization.PASTORAL.value: SpecializationSpec(
        id="PASTORAL",
        label="Pastoral",
        economy_type="Pastoral Herding & Fur Trade",
        food_bonus=0.08,
        defense_bonus=0.25,
        military_bonus=0.04,
        research_bonus=0.0,
        arcane_bonus=0.0,
        preferred_buildings=("market", "barracks", "temple"),
        name_prefixes=("Frost", "Wind", "Steppe", "Hearth", "Rime", "Stag", "Elk", "Moor"),
        name_suffixes=("stead", "drift", "camp", "fold", "reach", "crossing"),
        district_name="Stockyards & Tannery Commons",
        district_buildings=("Herd Pens & Corrals", "Furriers' Hall", "Caravan Stables"),
    ),
}


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    """Single validation diagnostic produced by CivilizationValidator (Step 5.6)."""

    severity: str  # "ERROR" | "WARNING"
    code: str
    entity_type: str  # "settlement" | "faction" | "placement"
    entity_id: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {
            "severity": self.severity,
            "code": self.code,
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "message": self.message,
        }


@dataclass(slots=True)
class CivilizationValidationReport:
    """Structured audit report across all living settlements and civilizations."""

    valid: bool = True
    issues: list[ValidationIssue] = field(default_factory=list)
    realigned_settlement_ids: list[int] = field(default_factory=list)
    blocked_polities: dict[int, str] = field(default_factory=dict)

    def summary_dict(self) -> dict[str, object]:
        errors = sum(1 for i in self.issues if i.severity == "ERROR")
        warnings = sum(1 for i in self.issues if i.severity == "WARNING")
        return {
            "valid": self.valid,
            "errors": errors,
            "warnings": warnings,
            "realigned_count": len(self.realigned_settlement_ids),
            "blocked_polities_count": len(self.blocked_polities),
            "issues": [i.to_dict() for i in self.issues[:30]],
        }


# ------------------------------------------------------------------
# Step 5.1 — Unified 6-Factor Settlement Placement Scorer
# ------------------------------------------------------------------
def _clamp01(v: float) -> float:
    if v < 0.0:
        return 0.0
    if v > 1.0:
        return 1.0
    return v


def score_settlement_tile(
    world_map: WorldMap,
    tile: MapTile,
    subrace_id: str,
    existing_coords: tuple[tuple[float, float], ...] | list[tuple[float, float]] = (),
) -> PlacementScore:
    """
    Evaluate a MapTile across all 6 Step 5.1 criteria:
      1. Water (river, delta, lake, coast, underground aquifer, rainfall)
      2. Fertile land (fertile_soil + base_food_yield)
      3. Resources (mineral deposits, coal, precious stones, magical minerals, timber)
      4. Trade accessibility (coast, navigable river/delta, gentle terrain, proximity to hubs)
      5. Terrain (race habitat fitness + landform buildability)
      6. Defensive advantage (base_defense, elevation/hills/plateaus/mountains, cover)
    """
    if tile.biome == Biome.OCEAN or tile.carrying_capacity <= 0:
        return PlacementScore(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

    spec = get_race_spec(subrace_id)
    lf = tile.landform.value if hasattr(tile.landform, "value") else str(tile.landform)
    res = tile.resources

    # 1. Water
    water = 0.15 + tile.rainfall * 0.25
    if tile.is_delta:
        water += 0.55
    elif tile.river_id is not None:
        water += 0.50
    if tile.is_lake:
        water += 0.45
    if tile.biome == Biome.COASTAL:
        water += 0.35
    if tile.has_underground_water:
        water += 0.45 if tile.biome == Biome.UNDERGROUND else 0.20
    water = round(_clamp01(water), 3)

    # 2. Fertile land
    fertile_soil = res.get("fertile_soil", 0.0)
    food_norm = _clamp01((tile.base_food_yield - 0.55) / 0.85)
    fertile_land = round(_clamp01(0.55 * fertile_soil + 0.45 * food_norm), 3)

    # 3. Natural resources (non-soil wealth & raw materials)
    res_vals = [
        res.get("iron", 0.0),
        res.get("copper", 0.0),
        res.get("gold", 0.0),
        res.get("silver", 0.0),
        res.get("coal", 0.0),
        res.get("precious_stones", 0.0),
        res.get("magical_minerals", 0.0),
        res.get("timber", 0.0),
    ]
    top_res = max(res_vals) if res_vals else 0.0
    active_res = sum(1 for v in res_vals if v >= 0.22)
    resources = round(_clamp01(0.55 * top_res + 0.25 * min(1.0, active_res / 3.0) + 0.20 * tile.mineral_richness), 3)

    # 4. Trade accessibility
    trade = 0.18
    if tile.biome == Biome.COASTAL:
        trade += 0.42
    if tile.is_delta:
        trade += 0.38
    elif tile.river_id is not None:
        trade += 0.28
    if lf in ("PLAIN", "VALLEY", "BASIN"):
        trade += 0.18
    elif lf == "MOUNTAIN":
        trade -= 0.12
    if existing_coords:
        best_dist = min(math.hypot(tile.x - ox, tile.y - oy) for ox, oy in existing_coords)
        if 7.0 <= best_dist <= 22.0:
            trade += 0.18
        elif best_dist <= 32.0:
            trade += 0.09
    trade_accessibility = round(_clamp01(trade), 3)

    # 5. Terrain (habitat fitness + landform suitability for race)
    fitness = world_map.compute_habitat_fitness(subrace_id, tile)
    fit_norm = _clamp01((fitness - 0.55) / 0.85)
    lf_bonus = 0.0
    if lf in ("VALLEY", "PLAIN", "BASIN"):
        lf_bonus = 0.22
    elif lf in ("HILL", "PLATEAU"):
        lf_bonus = 0.26 if spec.race in ("Dwarf", "Dragonborn") else 0.15
    elif lf == "MOUNTAIN":
        lf_bonus = 0.28 if spec.race in ("Dwarf", "Dragonborn") else -0.05
    terrain = round(_clamp01(0.75 * fit_norm + lf_bonus), 3)

    # 6. Defensive advantage
    def_score = _clamp01((tile.base_defense - 0.8) / 3.4) * 0.55
    if lf == "MOUNTAIN":
        def_score += 0.35
    elif lf in ("PLATEAU", "HILL"):
        def_score += 0.25
    elif lf == "VALLEY":
        def_score += 0.12
    if tile.river_id is not None or tile.biome in (Biome.UNDERGROUND, Biome.FOREST):
        def_score += 0.14
    if tile.is_danger_zone and not spec.has_trait("fire_resistance"):
        def_score -= 0.08
    defensive_advantage = round(_clamp01(def_score), 3)

    total = round(
        0.20 * water
        + 0.19 * fertile_land
        + 0.17 * resources
        + 0.15 * trade_accessibility
        + 0.16 * terrain
        + 0.13 * defensive_advantage,
        3,
    )
    return PlacementScore(
        water=water,
        fertile_land=fertile_land,
        resources=resources,
        trade_accessibility=trade_accessibility,
        terrain=terrain,
        defensive_advantage=defensive_advantage,
        total=total,
    )


# ------------------------------------------------------------------
# Step 5.2 & 5.3 — Settlement Identity, Specialization & O(1) Bonuses
# ------------------------------------------------------------------
def _score_specializations(
    world: World,
    s: Settlement,
    tile: MapTile | None,
) -> dict[str, float]:
    """Score all 8 specializations against tile resources, hydrology, ley flux, ecology, biome & race."""
    res = tile.resources if tile is not None else {}
    lf = (tile.landform.value if hasattr(tile.landform, "value") else str(tile.landform)) if tile is not None else "PLAIN"
    has_river = (tile.river_id is not None) if tile is not None else False
    is_delta = bool(tile.is_delta) if tile is not None else False
    is_coastal = s.biome == Biome.COASTAL
    spec = get_race_spec(s.subrace_id)

    # Check live EcoZone canopy cover for Timber viability
    canopy = 85.0
    if world.eco_zones:
        from simworld.ecology import get_eco_zone

        ez = get_eco_zone(world, s.x, s.y, s.biome)
        if ez is not None:
            canopy = ez.canopy_cover

    timber_val = res.get("timber", 0.0)
    iron_val = res.get("iron", 0.0)
    copper_val = res.get("copper", 0.0)
    coal_val = res.get("coal", 0.0)
    gold_val = res.get("gold", 0.0)
    silver_val = res.get("silver", 0.0)
    gems_val = res.get("precious_stones", 0.0)
    mag_min = res.get("magical_minerals", 0.0)
    fertile = res.get("fertile_soil", 0.0)

    scores: dict[str, float] = {}

    # 1. TIMBER (needs Forest or strong timber deposit + non-deforested canopy)
    if (s.biome == Biome.FOREST or timber_val >= 0.30) and canopy >= 28.0:
        scores["TIMBER"] = (
            timber_val * 1.15
            + (0.45 if s.biome == Biome.FOREST else 0.0)
            + (0.18 if spec.race == "Elf" else 0.0)
            + (canopy / 250.0)
        )
    else:
        scores["TIMBER"] = -1.0

    # 2. METALLURGY (needs iron/copper/coal or volcanic/underground ore richness)
    metal_base = max(iron_val, copper_val) + 0.55 * coal_val
    if metal_base >= 0.24 or (tile is not None and tile.mineral_richness >= 0.62 and s.biome in (Biome.VOLCANIC, Biome.UNDERGROUND)):
        scores["METALLURGY"] = (
            metal_base * 1.10
            + (0.35 if s.biome in (Biome.VOLCANIC, Biome.UNDERGROUND) else 0.0)
            + (0.25 if spec.race in ("Dwarf", "Dragonborn") else 0.0)
        )
    else:
        scores["METALLURGY"] = -1.0

    # 3. MARITIME_TRADE (needs coastal or delta or major river trade access)
    if is_coastal or is_delta or (has_river and s.biome in (Biome.PLAINS, Biome.COASTAL)):
        scores["MARITIME_TRADE"] = (
            (0.95 if is_coastal else (0.72 if is_delta else 0.42))
            + (0.22 if "harbor" in s.buildings else 0.0)
            + (0.18 if spec.has_trait("coastal_trade") or spec.has_trait("trade_bonus") else 0.0)
        )
    else:
        scores["MARITIME_TRADE"] = -1.0

    # 4. AGRICULTURE (needs fertile soil / arable surface biome)
    if s.biome in (Biome.PLAINS, Biome.COASTAL, Biome.FOREST) and (fertile >= 0.25 or (tile is not None and tile.base_food_yield >= 0.95)):
        scores["AGRICULTURE"] = (
            fertile * 1.10
            + (0.35 if s.biome == Biome.PLAINS else 0.0)
            + (0.20 if (has_river or is_delta) else 0.0)
            + (0.18 if spec.race in ("Human", "Halfling") else 0.0)
        )
    else:
        scores["AGRICULTURE"] = -1.0

    # 5. MAGICAL_RESEARCH (needs ley flux or magical minerals or active Academy)
    if s.ley_flux >= 0.30 or mag_min >= 0.26 or s.has_academy:
        scores["MAGICAL_RESEARCH"] = (
            s.ley_flux * 1.05
            + mag_min * 1.15
            + (0.40 if s.has_academy else 0.0)
            + (0.20 if spec.race in ("Elf", "Tiefling", "Aasimar") else 0.0)
        )
    else:
        scores["MAGICAL_RESEARCH"] = -1.0

    # 6. MINING (needs gold, silver, precious stones, or underground mineral richness)
    precious = max(gold_val, silver_val, gems_val)
    if precious >= 0.22 or s.biome == Biome.UNDERGROUND or (tile is not None and tile.mineral_richness >= 0.58):
        scores["MINING"] = (
            precious * 1.15
            + (0.48 if s.biome == Biome.UNDERGROUND else 0.0)
            + (0.25 if lf in ("MOUNTAIN", "HILL") else 0.0)
            + (0.22 if spec.race == "Dwarf" else 0.0)
        )
    else:
        scores["MINING"] = -1.0

    # 7. FORTRESS_BASTION (high-defense terrain, mountain/plateau/hill, or danger zone frontier)
    if lf in ("MOUNTAIN", "PLATEAU", "HILL") or s.is_danger_zone or s.biome == Biome.VOLCANIC:
        scores["FORTRESS_BASTION"] = (
            (0.45 if lf == "MOUNTAIN" else (0.34 if lf in ("PLATEAU", "HILL") else 0.15))
            + (0.38 if s.is_danger_zone else 0.0)
            + (0.22 if spec.has_trait("fortress_mastery") else 0.0)
            + (0.18 if "barracks" in s.buildings else 0.0)
        )
    else:
        scores["FORTRESS_BASTION"] = 0.10

    # 8. PASTORAL (Tundra, steppes, upland plains/hills — resilient fallback for cold/frontier land)
    if s.biome in (Biome.TUNDRA, Biome.PLAINS, Biome.FOREST) or lf in ("HILL", "PLATEAU"):
        scores["PASTORAL"] = (
            (0.85 if s.biome == Biome.TUNDRA else 0.28)
            + (0.16 if lf in ("HILL", "PLATEAU") else 0.0)
            + (0.15 if spec.race in ("Halfling", "Half-Orc") else 0.0)
        )
    else:
        scores["PASTORAL"] = 0.05

    return scores


def derive_settlement_government(world: World, s: Settlement) -> str:
    """Derive local settlement government form from faction polity, culture, specialization, and faith."""
    fac = world.factions.get(s.faction_id)
    cul = world.cultures.get(s.culture_id) if s.culture_id else None
    legal = cul.legal_system if cul is not None else ""
    ethos = cul.ethos if cul is not None else ""

    if s.is_apocalyptic_cult or legal == "Theocratic Canon" or (s.faith_devotion >= 0.85 and "temple" in s.buildings):
        return "Theocratic Synod"
    if s.specialization == "MAGICAL_RESEARCH" or legal == "Arcane Compact" or (s.has_academy and s.arcane_level >= 3.5):
        return "Magocratic Conclave"
    if fac is not None and fac.tier == FactionTier.MERCHANT_REPUBLIC:
        return "Merchant Oligarchy"
    if s.specialization == "MARITIME_TRADE" or legal == "Guild Contract Law" or "Mercantile" in ethos:
        return "Merchant Oligarchy"
    if fac is not None and fac.tier == FactionTier.TRIBAL_CONFEDERATION:
        return "Tribal Chieftaincy"
    if s.specialization == "FORTRESS_BASTION" or (fac is not None and fac.ideology == "Militarist" and s.is_danger_zone):
        return "Citadel Stratocracy"
    if legal == "Elders' Consensus" or s.race in ("Elf", "Halfling"):
        return "Council of Elders"
    if fac is not None and fac.tier in (FactionTier.KINGDOM, FactionTier.EMPIRE):
        return "Hereditary Monarchy"
    return "Free Civic Assembly"


def derive_settlement_architecture(world: World, s: Settlement, tile: MapTile | None) -> str:
    """Derive architecture style synced with Culture (when present) or geography + specialization."""
    if s.culture_id and s.culture_id in world.cultures:
        return world.cultures[s.culture_id].architecture_style
    by_biome = {
        Biome.COASTAL: "Limestone Sea-Terraces",
        Biome.PLAINS: "Timber-Keep & Stone",
        Biome.FOREST: "Carved Heartwood Halls",
        Biome.VOLCANIC: "Basalt Crucible Keeps",
        Biome.TUNDRA: "Frost-Timber Longhalls",
        Biome.UNDERGROUND: "Carved Basalt Vaults",
        Biome.CORRUPTED_WASTELAND: "Obsidian Ash-Citadels",
    }
    if s.specialization == "MAGICAL_RESEARCH":
        return "Runic Crystal Spires"
    if tile is not None and getattr(tile.landform, "value", str(tile.landform)) == "MOUNTAIN":
        return "Terraced Stone Bastions"
    return by_biome.get(s.biome, "Timber-Keep & Stone")


def generate_specialized_settlement_name(
    specialization: str,
    biome: Biome,
    rng: random.Random,
    used_names: set[str],
) -> str:
    """Generate a thematic settlement name matching specialization (e.g., Thornhaven, Ironhold, Whiteharbor, Sunmere, Arcanum)."""
    spec = SPECIALIZATION_CATALOG.get(specialization)
    if spec is None:
        from simworld.worldgen import generate_region_name

        return generate_region_name(biome, rng, used_names)
    for _ in range(40):
        cand = f"{rng.choice(spec.name_prefixes)}{rng.choice(spec.name_suffixes)}"
        if cand not in used_names:
            return cand
    return f"{rng.choice(spec.name_prefixes)}{rng.choice(spec.name_suffixes)} {len(used_names) + 1}"


def assign_settlement_identity_and_specialization(
    world: World,
    s: Settlement,
    tile: MapTile | None = None,
    *,
    existing_coords: tuple[tuple[float, float], ...] | list[tuple[float, float]] = (),
    sync_defense: bool = True,
) -> SettlementSpecialization:
    """Assign full Step 5.1/5.2/5.3 placement scores, specialization, economy, government & architecture."""
    if tile is None and world.world_map is not None:
        tile = world.world_map.tile_at(s.x, s.y)

    if world.world_map is not None and tile is not None:
        ps = score_settlement_tile(world.world_map, tile, s.subrace_id, existing_coords=existing_coords)
        s.placement_scores = ps.to_dict()

    scores = _score_specializations(world, s, tile)
    best_id = max(sorted(scores.keys()), key=lambda k: scores[k])
    if scores[best_id] <= 0.0:
        best_id = SettlementSpecialization.PASTORAL.value if s.biome == Biome.TUNDRA else SettlementSpecialization.FORTRESS_BASTION.value

    sp_spec = SPECIALIZATION_CATALOG[best_id]
    s.specialization = sp_spec.id
    s.economy_type = sp_spec.economy_type
    s.government_type = derive_settlement_government(world, s)
    s.architecture_style = derive_settlement_architecture(world, s, tile)
    s.specialization_defense_bonus = sp_spec.defense_bonus

    if sync_defense and s.alive:
        from simworld.knowledge import recompute_settlement_derived_stats

        recompute_settlement_derived_stats(s)

    return SettlementSpecialization(sp_spec.id)


# Fast O(1) cross-system gameplay helpers (Step 5.3)
def get_settlement_specialization_food_bonus(s: Settlement) -> float:
    spec = SPECIALIZATION_CATALOG.get(s.specialization)
    return spec.food_bonus if spec is not None else 0.0


def get_settlement_specialization_research_bonus(s: Settlement) -> float:
    spec = SPECIALIZATION_CATALOG.get(s.specialization)
    return spec.research_bonus if spec is not None else 0.0


def get_settlement_specialization_arcane_bonus(s: Settlement) -> float:
    spec = SPECIALIZATION_CATALOG.get(s.specialization)
    return spec.arcane_bonus if spec is not None else 0.0


def get_settlement_specialization_defense_bonus(s: Settlement) -> float:
    spec = SPECIALIZATION_CATALOG.get(s.specialization)
    return spec.defense_bonus if spec is not None else 0.0


def get_faction_specialization_military_bonus(world: World, faction_id: int) -> float:
    towns = world.faction_settlements(faction_id)
    if not towns:
        return 0.0
    total = 0.0
    for st in towns:
        spec = SPECIALIZATION_CATALOG.get(st.specialization)
        if spec is not None:
            total += spec.military_bonus
    avg = total / len(towns)
    return round(min(0.18, avg), 3)


# ------------------------------------------------------------------
# Step 5.4 & 5.6 — Civilization Formation & CivilizationValidator
# ------------------------------------------------------------------
def _settlement_has_trade_access(world: World, s: Settlement) -> bool:
    if s.biome == Biome.COASTAL or s.specialization == "MARITIME_TRADE":
        return True
    if "harbor" in s.buildings or "market" in s.buildings:
        return True
    if world.world_map is not None:
        tile = world.world_map.tile_at(s.x, s.y)
        if tile.river_id is not None or tile.is_delta or tile.is_lake:
            return True
    return False


def _settlement_sustenance_ok(world: World, towns: list[Settlement]) -> bool:
    if not towns:
        return False
    for s in towns:
        if s.food >= max(30.0, s.population * 0.35):
            return True
        if s.specialization in ("AGRICULTURE", "MARITIME_TRADE", "PASTORAL", "TIMBER"):
            return True
        if world.world_map is not None:
            tile = world.world_map.tile_at(s.x, s.y)
            if tile.base_food_yield >= 0.75 or tile.mineral_richness >= 0.45:
                return True
    return False


class CivilizationValidator:
    """Step 5.6: Hybrid strict validator blocking impossible placements/polities & auditing settlements."""

    @staticmethod
    def validate_settlement_placement(
        world_map: WorldMap,
        tile: MapTile,
        subrace_id: str,
    ) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []
        tid = f"{tile.x},{tile.y}"
        if tile.biome == Biome.OCEAN:
            issues.append(
                ValidationIssue(
                    severity="ERROR",
                    code="UNVIABLE_OCEAN_TILE",
                    entity_type="placement",
                    entity_id=tid,
                    message=f"Tile ({tile.x},{tile.y}) is OCEAN and cannot support a settlement.",
                )
            )
            return issues
        if tile.carrying_capacity <= 0:
            issues.append(
                ValidationIssue(
                    severity="ERROR",
                    code="ZERO_CARRYING_CAPACITY",
                    entity_type="placement",
                    entity_id=tid,
                    message=f"Tile ({tile.x},{tile.y}) has zero carrying capacity.",
                )
            )
        ps = score_settlement_tile(world_map, tile, subrace_id)
        if ps.water < 0.12 and ps.fertile_land < 0.10 and ps.resources < 0.15:
            issues.append(
                ValidationIssue(
                    severity="ERROR",
                    code="INSUFFICIENT_SURVIVAL_BASIS",
                    entity_type="placement",
                    entity_id=tid,
                    message=(
                        f"Tile ({tile.x},{tile.y}) lacks water ({ps.water}), fertile land ({ps.fertile_land}), "
                        f"and resources ({ps.resources}) to sustain a settlement."
                    ),
                )
            )
        return issues

    @staticmethod
    def validate_settlement_specialization(
        world: World,
        s: Settlement,
        tile: MapTile | None = None,
    ) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []
        if tile is None and world.world_map is not None:
            tile = world.world_map.tile_at(s.x, s.y)
        res = tile.resources if tile is not None else {}
        sp = s.specialization
        sid = str(s.id)

        if sp not in SPECIALIZATION_CATALOG:
            issues.append(
                ValidationIssue(
                    severity="ERROR",
                    code="UNKNOWN_SPECIALIZATION",
                    entity_type="settlement",
                    entity_id=sid,
                    message=f"{s.name} has unknown specialization '{sp}'.",
                )
            )
            return issues

        if sp == "TIMBER":
            canopy = 85.0
            if world.eco_zones:
                from simworld.ecology import get_eco_zone

                ez = get_eco_zone(world, s.x, s.y, s.biome)
                if ez is not None:
                    canopy = ez.canopy_cover
            if (s.biome != Biome.FOREST and res.get("timber", 0.0) < 0.25) or canopy < 25.0:
                issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        code="UNSUPPORTED_TIMBER_SPEC",
                        entity_type="settlement",
                        entity_id=sid,
                        message=f"{s.name} claims TIMBER specialization without forest/timber support (canopy={canopy:.1f}).",
                    )
                )
        elif sp == "MARITIME_TRADE":
            has_water_trade = (
                s.biome == Biome.COASTAL
                or (tile is not None and (tile.river_id is not None or tile.is_delta))
            )
            if not has_water_trade:
                issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        code="UNSUPPORTED_MARITIME_SPEC",
                        entity_type="settlement",
                        entity_id=sid,
                        message=f"{s.name} claims MARITIME_TRADE without coastal, delta, or river access.",
                    )
                )
        elif sp == "MAGICAL_RESEARCH":
            if s.ley_flux < 0.25 and res.get("magical_minerals", 0.0) < 0.20 and not s.has_academy:
                issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        code="UNSUPPORTED_ARCANE_SPEC",
                        entity_type="settlement",
                        entity_id=sid,
                        message=f"{s.name} claims MAGICAL_RESEARCH without ley flux, magical minerals, or Academy.",
                    )
                )
        elif sp == "METALLURGY":
            ore = max(res.get("iron", 0.0), res.get("copper", 0.0), res.get("coal", 0.0))
            if ore < 0.18 and s.biome not in (Biome.VOLCANIC, Biome.UNDERGROUND) and (tile is None or tile.mineral_richness < 0.55):
                issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        code="UNSUPPORTED_METALLURGY_SPEC",
                        entity_type="settlement",
                        entity_id=sid,
                        message=f"{s.name} claims METALLURGY without iron/copper/coal ore or volcanic/delve mineral base.",
                    )
                )
        elif sp == "MINING":
            precious = max(res.get("gold", 0.0), res.get("silver", 0.0), res.get("precious_stones", 0.0))
            if precious < 0.18 and s.biome != Biome.UNDERGROUND and (tile is None or tile.mineral_richness < 0.50):
                issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        code="UNSUPPORTED_MINING_SPEC",
                        entity_type="settlement",
                        entity_id=sid,
                        message=f"{s.name} claims MINING without precious mineral veins or subterranean geology.",
                    )
                )
        elif sp == "AGRICULTURE":
            if s.biome in (Biome.UNDERGROUND, Biome.VOLCANIC, Biome.CORRUPTED_WASTELAND):
                issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        code="UNSUPPORTED_AGRICULTURE_SPEC",
                        entity_type="settlement",
                        entity_id=sid,
                        message=f"{s.name} claims AGRICULTURE in non-arable biome {s.biome.value}.",
                    )
                )
        return issues

    @staticmethod
    def validate_civilization_formation(
        world: World,
        faction: Faction,
        target_tier: FactionTier,
        towns: list[Settlement],
    ) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []
        fid = str(faction.id)
        n_towns = len(towns)
        total_pop = sum(t.population for t in towns)
        avg_tech = (sum(t.tech_level for t in towns) / n_towns) if n_towns else 0.0

        if n_towns == 0 or total_pop <= 0:
            issues.append(
                ValidationIssue(
                    severity="ERROR",
                    code="CIV_NO_POPULATION",
                    entity_type="faction",
                    entity_id=fid,
                    message=f"Faction {faction.name} has no living settlements or population.",
                )
            )
            return issues

        if target_tier == FactionTier.EMPIRE:
            if n_towns < 5:
                issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        code="EMPIRE_TOO_FEW_SETTLEMENTS",
                        entity_type="faction",
                        entity_id=fid,
                        message=f"Empire requires >= 5 settlements (has {n_towns}).",
                    )
                )
            if total_pop < 600:
                issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        code="EMPIRE_INSUFFICIENT_POPULATION",
                        entity_type="faction",
                        entity_id=fid,
                        message=f"Empire requires >= 600 total population (has {total_pop}).",
                    )
                )
            if not _settlement_sustenance_ok(world, towns):
                issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        code="EMPIRE_NO_SUSTENANCE",
                        entity_type="faction",
                        entity_id=fid,
                        message=f"Empire {faction.name} lacks resource or agricultural sustenance.",
                    )
                )
        elif target_tier == FactionTier.MERCHANT_REPUBLIC:
            trade_nodes = sum(1 for t in towns if _settlement_has_trade_access(world, t))
            has_market_or_harbor = any(("harbor" in t.buildings or "market" in t.buildings or t.specialization == "MARITIME_TRADE") for t in towns)
            if trade_nodes == 0 or (trade_nodes / n_towns) < 0.50:
                issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        code="REPUBLIC_NO_TRADE_ACCESS",
                        entity_type="faction",
                        entity_id=fid,
                        message=f"Merchant Republic requires >= 50% settlements with coastal/river/market trade access.",
                    )
                )
            if not has_market_or_harbor:
                issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        code="REPUBLIC_NO_COMMERCIAL_BASE",
                        entity_type="faction",
                        entity_id=fid,
                        message=f"Merchant Republic requires Harbor, Market, or Maritime Trade economy.",
                    )
                )
            if total_pop < 220:
                issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        code="REPUBLIC_INSUFFICIENT_POPULATION",
                        entity_type="faction",
                        entity_id=fid,
                        message=f"Merchant Republic requires >= 220 population (has {total_pop}).",
                    )
                )
        elif target_tier == FactionTier.TRIBAL_CONFEDERATION:
            if n_towns < 2:
                issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        code="TRIBAL_TOO_FEW_SETTLEMENTS",
                        entity_type="faction",
                        entity_id=fid,
                        message=f"Tribal Confederation requires >= 2 settlements (has {n_towns}).",
                    )
                )
            if avg_tech >= 4.5 or any(t.urban_tier == "City" for t in towns):
                issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        code="TRIBAL_OVER_URBANIZED",
                        entity_type="faction",
                        entity_id=fid,
                        message=f"Tribal Confederation cannot remain tribal with City metropolises or high tech ({avg_tech:.1f}).",
                    )
                )
        elif target_tier == FactionTier.KINGDOM:
            if n_towns < 2:
                issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        code="KINGDOM_TOO_FEW_SETTLEMENTS",
                        entity_type="faction",
                        entity_id=fid,
                        message=f"Kingdom requires >= 2 settlements (has {n_towns}).",
                    )
                )
            if total_pop < 160:
                issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        code="KINGDOM_INSUFFICIENT_POPULATION",
                        entity_type="faction",
                        entity_id=fid,
                        message=f"Kingdom requires >= 160 population (has {total_pop}).",
                    )
                )
        return issues

    @staticmethod
    def validate_world_civilizations(world: World) -> CivilizationValidationReport:
        report = CivilizationValidationReport(valid=True)
        for s in sorted(world.living_settlements(), key=lambda st: st.id):
            tile = world.world_map.tile_at(s.x, s.y) if world.world_map is not None else None
            if world.world_map is not None and tile is not None:
                p_issues = CivilizationValidator.validate_settlement_placement(world.world_map, tile, s.subrace_id)
                report.issues.extend(p_issues)
            sp_issues = CivilizationValidator.validate_settlement_specialization(world, s, tile)
            report.issues.extend(sp_issues)

        by_faction: dict[int, list[Settlement]] = {}
        for s in world.living_settlements():
            by_faction.setdefault(s.faction_id, []).append(s)

        for fac in sorted(world.factions.values(), key=lambda f: f.id):
            if not fac.alive or fac.is_planar:
                continue
            towns = by_faction.get(fac.id, [])
            f_issues = CivilizationValidator.validate_civilization_formation(world, fac, fac.tier, towns)
            if any(i.severity == "ERROR" for i in f_issues):
                fac.civilization_valid = False
                report.blocked_polities[fac.id] = fac.tier.value
            else:
                fac.civilization_valid = True
            report.issues.extend(f_issues)

        report.valid = not any(i.severity == "ERROR" for i in report.issues)
        return report


def evaluate_faction_polity(
    world: World,
    faction: Faction,
    towns: list[Settlement],
) -> tuple[FactionTier, str, list[ValidationIssue]]:
    """
    Step 5.4 + 5.6: Deterministically classify a Faction into one of the 5 polities
    (City-State, Tribal Confederation, Merchant Republic, Kingdom, Empire) and validate
    its population, territory, trade/resource, and urbanization prerequisites.
    """
    if not towns:
        return FactionTier.CITY_STATE, "Free Civic Council", []

    n_towns = len(towns)
    total_pop = sum(t.population for t in towns)
    avg_tech = sum(t.tech_level for t in towns) / n_towns
    has_city = any(t.urban_tier == "City" for t in towns)
    trade_nodes = sum(1 for t in towns if _settlement_has_trade_access(world, t))
    maritime_share = sum(1 for t in towns if t.specialization == "MARITIME_TRADE" or t.biome == Biome.COASTAL) / n_towns
    frontier_share = sum(1 for t in towns if t.specialization in ("PASTORAL", "TIMBER", "FORTRESS_BASTION")) / n_towns
    has_commercial_building = any(("harbor" in t.buildings or "market" in t.buildings or t.specialization == "MARITIME_TRADE") for t in towns)

    cap = world.settlements.get(faction.capital_settlement_id) or towns[0]
    cap_cul = world.cultures.get(cap.culture_id) if cap.culture_id else None
    ethos = cap_cul.ethos if cap_cul is not None else ""
    legal = cap_cul.legal_system if cap_cul is not None else ""

    # Determine candidate polity hierarchy in priority order
    candidates: list[FactionTier] = []
    if n_towns >= 5:
        candidates.append(FactionTier.EMPIRE)

    is_mercantile_profile = (
        has_commercial_building
        and (trade_nodes / n_towns) >= 0.50
        and (
            maritime_share >= 0.50
            or "Mercantile" in ethos
            or "Guild-Republic" in ethos
            or legal == "Guild Contract Law"
            or faction.ideology == "Mercantile"
        )
        and (n_towns >= 2 or (total_pop >= 1200 and cap.urban_tier in ("Town", "City")))
    )
    if is_mercantile_profile:
        candidates.append(FactionTier.MERCHANT_REPUBLIC)

    is_tribal_profile = (
        n_towns >= 2
        and not has_city
        and avg_tech < 3.2
        and (
            frontier_share >= 0.50
            or "Clan" in ethos
            or "Survivalist" in ethos
            or "Frontier" in ethos
            or faction.race in ("Half-Orc",)
            or (cap.biome in (Biome.TUNDRA, Biome.FOREST) and avg_tech < 2.2)
        )
    )
    if is_tribal_profile:
        candidates.append(FactionTier.TRIBAL_CONFEDERATION)

    if n_towns >= 2:
        candidates.append(FactionTier.KINGDOM)

    candidates.append(FactionTier.CITY_STATE)

    # Gate candidates through CivilizationValidator (hard-reject invalid polities, fall back cleanly)
    chosen_tier = FactionTier.CITY_STATE
    collected_issues: list[ValidationIssue] = []
    for cand in candidates:
        errs = CivilizationValidator.validate_civilization_formation(world, faction, cand, towns)
        if not any(e.severity == "ERROR" for e in errs):
            chosen_tier = cand
            break
        collected_issues.extend(errs)

    # Derive polity-level government_type
    if chosen_tier == FactionTier.EMPIRE:
        if any(t.specialization == "MAGICAL_RESEARCH" and t.has_academy for t in towns) and legal == "Arcane Compact":
            gov = "Arcane Imperium"
        elif legal == "Theocratic Canon":
            gov = "Sacred Imperial Theocracy"
        else:
            gov = "Imperial Autocracy"
    elif chosen_tier == FactionTier.MERCHANT_REPUBLIC:
        gov = "Grand Merchant Senate"
    elif chosen_tier == FactionTier.TRIBAL_CONFEDERATION:
        gov = "Council of Clan Chieftains"
    elif chosen_tier == FactionTier.KINGDOM:
        if legal == "Arcane Compact":
            gov = "Magocratic Realm"
        elif legal == "Theocratic Canon":
            gov = "Theocratic Kingdom"
        elif legal == "Elders' Consensus":
            gov = "High Council Monarchy"
        else:
            gov = "Feudal Monarchy"
    else:
        gov = cap.government_type if cap.government_type else "Free Civic Council"

    return chosen_tier, gov, collected_issues


def realign_degraded_specializations_5y(
    world: World,
    rng: random.Random,
    emit: EmitFn | None = None,
) -> int:
    """Every 5 years: validate living settlement specializations and deterministically realign degraded ones."""
    if world.year % 5 != 0:
        return 0
    shifted = 0
    for s in sorted(world.living_settlements(), key=lambda st: st.id):
        tile = world.world_map.tile_at(s.x, s.y) if world.world_map is not None else None
        issues = CivilizationValidator.validate_settlement_specialization(world, s, tile)
        if not any(i.severity == "ERROR" for i in issues):
            continue
        old_spec = s.specialization
        new_spec = assign_settlement_identity_and_specialization(world, s, tile, sync_defense=True)
        if new_spec.value != old_spec:
            shifted += 1
            from simworld.urban import generate_or_sync_urban_layout

            generate_or_sync_urban_layout(world, s)
            if emit is not None and (world.year - s.last_specialization_shift_year) >= 120:
                s.last_specialization_shift_year = world.year
                old_lbl = SPECIALIZATION_CATALOG[old_spec].label if old_spec in SPECIALIZATION_CATALOG else old_spec
                new_lbl = SPECIALIZATION_CATALOG[new_spec.value].label
                emit(
                    "SPECIALIZATION_SHIFTED",
                    5,
                    f"ECONOMIC REALIGNMENT: Changing local resources shifted {s.name} from {old_lbl} "
                    f"to {new_lbl} ({s.economy_type}).",
                    [s.ruler_id] if s.ruler_id else [],
                    s.id,
                )
    return shifted


def initialize_civilization_identities(world: World) -> CivilizationValidationReport:
    """
    Year-0 CivilizationIdentityGenerator entrypoint:
    Assigns 6-factor placement scores, 9-pillar identities, validated specializations,
    dynamic urban layouts, and initial polity governments across all Year-0 settlements & factions.
    """
    from simworld.urban import generate_or_sync_urban_layout

    living = sorted(world.living_settlements(), key=lambda st: st.id)
    all_coords = [(s.x, s.y) for s in living]

    for s in living:
        other_coords = [(ox, oy) for ox, oy in all_coords if not (ox == s.x and oy == s.y)]
        tile = world.world_map.tile_at(s.x, s.y) if world.world_map is not None else None
        assign_settlement_identity_and_specialization(
            world, s, tile, existing_coords=other_coords, sync_defense=True
        )
        generate_or_sync_urban_layout(world, s)

    by_faction: dict[int, list[Settlement]] = {}
    for s in living:
        by_faction.setdefault(s.faction_id, []).append(s)

    for fac in sorted(world.factions.values(), key=lambda f: f.id):
        if not fac.alive or fac.is_planar:
            continue
        towns = by_faction.get(fac.id, [])
        tier, gov, _ = evaluate_faction_polity(world, fac, towns)
        fac.tier = tier
        fac.government_type = gov
        fac.civilization_valid = True

    return CivilizationValidator.validate_world_civilizations(world)
