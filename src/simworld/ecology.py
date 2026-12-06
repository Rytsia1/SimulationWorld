"""Biome-Level Ecology System: Forgotten Realms Flora, Fauna, Overhunting, Extinction, Domestication & Blight."""

from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from simworld.models import Biome, Character, EcoZone, Faction, Settlement, World
from simworld.pantheon import (
    get_nature_apex_reduction,
    get_nature_cleansing_bonus,
    get_settlement_domain_modifier,
    get_tempest_kraken_resistance,
    handle_mass_casualty_faith_shock,
)
from simworld.races import get_race_spec
from simworld.species import (
    SPECIES_BY_NAME,
    SPECIES_REGISTRY,
    SpeciesCategory,
    TrophicRole,
)
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]
DestroySettlementFn = Callable[[Settlement, str, int], None]

SECTOR_LABELS: tuple[str, ...] = ("NW", "N", "NE", "W", "C", "E", "SW", "S", "SE")

NATURAL_BIOMES: tuple[Biome, ...] = (
    Biome.FOREST,
    Biome.UNDERGROUND,
    Biome.TUNDRA,
    Biome.VOLCANIC,
    Biome.COASTAL,
    Biome.PLAINS,
)


@dataclass(frozen=True, slots=True)
class DomesticationSpec:
    id: str
    biome: str
    species: str
    label: str
    kind: str  # "livestock" or "apex"
    military_bonus: float
    food_bonus: float
    defense_bonus: float


@dataclass(frozen=True, slots=True)
class BiomeEcologySpec:
    biome: str
    flora: tuple[str, ...]
    livestock: tuple[str, ...]
    apex: tuple[str, ...]
    resource_regen: float
    apex_regen: float
    domestications: tuple[DomesticationSpec, ...]


def _load_ecology_config() -> tuple[dict[str, BiomeEcologySpec], dict[str, DomesticationSpec]]:
    path = Path(__file__).with_name("ecology.json")
    raw = json.loads(path.read_text(encoding="utf-8"))
    biomes: dict[str, BiomeEcologySpec] = {}
    dom_catalog: dict[str, DomesticationSpec] = {}
    for b_name, data in raw["biomes"].items():
        doms: list[DomesticationSpec] = []
        for d in data.get("domestications", []):
            dspec = DomesticationSpec(
                id=d["id"],
                biome=b_name,
                species=d["species"],
                label=d["label"],
                kind=d["kind"],
                military_bonus=float(d.get("military_bonus", 0.0)),
                food_bonus=float(d.get("food_bonus", 0.0)),
                defense_bonus=float(d.get("defense_bonus", 0.0)),
            )
            doms.append(dspec)
            dom_catalog[dspec.id] = dspec
        biomes[b_name] = BiomeEcologySpec(
            biome=b_name,
            flora=tuple(data.get("flora", [])),
            livestock=tuple(data.get("livestock", [])),
            apex=tuple(data.get("apex", [])),
            resource_regen=float(data.get("resource_regen", 2.0)),
            apex_regen=float(data.get("apex_regen", 2.0)),
            domestications=tuple(doms),
        )
    return biomes, dom_catalog


ECOLOGY_CONFIG: dict[str, BiomeEcologySpec] = {}
DOMESTICATION_CATALOG: dict[str, DomesticationSpec] = {}
ECOLOGY_CONFIG, DOMESTICATION_CATALOG = _load_ecology_config()


def sector_for_coord(x: float, y: float, width: int = 60, height: int = 60) -> int:
    """Map any (x, y) coordinate onto a 3x3 macro-sector index (0..8)."""
    sx = int((x * 3.0) / (width if width > 0 else 1))
    if sx < 0:
        sx = 0
    elif sx > 2:
        sx = 2
    sy = int((y * 3.0) / (height if height > 0 else 1))
    if sy < 0:
        sy = 0
    elif sy > 2:
        sy = 2
    return sy * 3 + sx


def _build_zone_from_tiles(
    zid: str,
    sec: int,
    biome: Biome,
    tiles: list[object],
    spec: BiomeEcologySpec,
    rng: random.Random,
) -> EcoZone:
    """Aggregate Phase 3 tile geography/climate/resources and seed habitat-compatible species (Step 4.3)."""
    n = float(len(tiles))
    cx = sum(t.x for t in tiles) / n  # type: ignore[attr-defined]
    cy = sum(t.y for t in tiles) / n  # type: ignore[attr-defined]
    mean_temp = round(sum(getattr(t, "temperature", 15.0) for t in tiles) / n, 2)
    mean_rain = round(sum(getattr(t, "rainfall", 0.5) for t in tiles) / n, 3)
    mean_hum = round(sum(getattr(t, "humidity", 0.5) for t in tiles) / n, 3)
    mean_elev = round(sum(getattr(t, "elevation", 0.4) for t in tiles) / n, 3)
    has_water = any(
        getattr(t, "river_id", None) is not None
        or getattr(t, "is_lake", False)
        or getattr(t, "is_delta", False)
        for t in tiles
    )
    has_aquifer = any(getattr(t, "has_underground_water", False) for t in tiles)

    lf_counts: dict[str, int] = {}
    res_sums: dict[str, float] = {}
    for t in tiles:
        lf = getattr(t, "landform", "PLAIN")
        lf_str = lf.value if hasattr(lf, "value") else str(lf)
        lf_counts[lf_str] = lf_counts.get(lf_str, 0) + 1
        for rk, rv in getattr(t, "resources", {}).items():
            res_sums[rk] = res_sums.get(rk, 0.0) + float(rv)
    dom_lf = max(sorted(lf_counts.keys()), key=lambda k: lf_counts[k]) if lf_counts else "PLAIN"
    res_profile = {rk: round(rv / n, 3) for rk, rv in sorted(res_sums.items()) if rv > 0.0}

    # Score every species in SPECIES_REGISTRY against this zone's real Phase 3 geography & climate
    compatible = SPECIES_REGISTRY.compatible_species_for_habitat(
        biome=biome.value,
        landform=dom_lf,
        temperature=mean_temp,
        rainfall=mean_rain,
        humidity=mean_hum,
        elevation=mean_elev,
        has_water=has_water,
        has_aquifer=has_aquifer,
        ley_flux=0.0,
        resources=res_profile,
        min_suitability=0.25,
    )
    species_pops: dict[str, float] = {}
    for sp_spec, suit in compatible:
        base_lo = 45.0 + suit * 20.0
        base_hi = 62.0 + suit * 26.0
        species_pops[sp_spec.name] = round(clamp(rng.uniform(base_lo, base_hi), 25.0, 92.0), 1)

    # Guarantee all established canonical biome flora/livestock/apex from ecology.json are represented
    for fl in spec.flora:
        species_pops.setdefault(fl, round(rng.uniform(65.0, 88.0), 1))
    for lv in spec.livestock:
        species_pops.setdefault(lv, round(rng.uniform(55.0, 80.0), 1))

    apex_pops: dict[str, float] = {}
    for sp in spec.apex:
        if sp == "True Dragons":
            val = round(rng.uniform(72.0, 88.0), 1)
        else:
            val = round(rng.uniform(56.0, 82.0), 1)
        apex_pops[sp] = val
        species_pops[sp] = val
    species_pops = dict(sorted(species_pops.items()))

    init_canopy = (
        round(rng.uniform(82.0, 96.0), 1)
        if biome == Biome.FOREST
        else (round(rng.uniform(45.0, 65.0), 1) if biome in (Biome.PLAINS, Biome.COASTAL) else 30.0)
    )

    return EcoZone(
        id=zid,
        sector_id=sec,
        biome=biome,
        center_x=round(cx, 2),
        center_y=round(cy, 2),
        tile_count=len(tiles),
        resource_abundance=round(rng.uniform(68.0, 90.0), 1),
        apex_populations=apex_pops,
        species_populations=species_pops,
        mean_temperature=mean_temp,
        mean_rainfall=mean_rain,
        mean_humidity=mean_hum,
        mean_elevation=mean_elev,
        dominant_landform=dom_lf,
        has_water=has_water,
        has_aquifer=has_aquifer,
        resource_profile=res_profile,
        canopy_cover=init_canopy,
    )


def initialize_eco_zones(world: World, rng: random.Random) -> None:
    """Partition the 60x60 WorldMap into ~24-36 deterministic Spatial Biome Eco-Zones with species distributions."""
    world.eco_zones.clear()
    world.eco_zone_index.clear()
    world.extinct_species.clear()
    wm = world.world_map
    if wm is None:
        return

    buckets: dict[tuple[int, Biome], list[object]] = {}
    for tile in wm.tiles:
        if tile.biome not in NATURAL_BIOMES:
            continue
        sec = sector_for_coord(tile.x, tile.y, wm.width, wm.height)
        buckets.setdefault((sec, tile.biome), []).append(tile)

    for (sec, biome), tile_list in sorted(buckets.items(), key=lambda kv: (kv[0][0], kv[0][1].value)):
        if len(tile_list) < 4:
            continue
        spec = ECOLOGY_CONFIG.get(biome.value)
        if spec is None:
            continue
        zid = f"{SECTOR_LABELS[sec]}_{biome.value}"
        world.eco_zones[zid] = _build_zone_from_tiles(zid, sec, biome, tile_list, spec, rng)

    # Ensure every natural biome present on the map has at least one EcoZone even if scattered
    existing_biomes = {z.biome for z in world.eco_zones.values()}
    for biome in NATURAL_BIOMES:
        if biome in existing_biomes:
            continue
        tiles = [t for t in wm.tiles if t.biome == biome]
        if not tiles:
            continue
        spec = ECOLOGY_CONFIG[biome.value]
        cx = sum(t.x for t in tiles) / len(tiles)
        cy = sum(t.y for t in tiles) / len(tiles)
        sec = sector_for_coord(cx, cy, wm.width, wm.height)
        zid = f"{SECTOR_LABELS[sec]}_{biome.value}"
        world.eco_zones[zid] = _build_zone_from_tiles(zid, sec, biome, tiles, spec, rng)

    # Precompute O(1) lookup table for all 9 sectors x 6 natural biomes
    by_biome: dict[Biome, list[EcoZone]] = {b: [] for b in NATURAL_BIOMES}
    for z in world.eco_zones.values():
        by_biome[z.biome].append(z)
    for sec in range(9):
        sx = (sec % 3 + 0.5) * (wm.width / 3.0)
        sy = (sec // 3 + 0.5) * (wm.height / 3.0)
        for biome in NATURAL_BIOMES:
            exact = world.eco_zones.get(f"{SECTOR_LABELS[sec]}_{biome.value}")
            if exact is not None:
                world.eco_zone_index[(sec, biome)] = exact
            elif by_biome[biome]:
                world.eco_zone_index[(sec, biome)] = min(
                    by_biome[biome],
                    key=lambda z: (z.center_x - sx) ** 2 + (z.center_y - sy) ** 2,
                )


def get_eco_zone(world: World, x: float, y: float, biome: Biome) -> EcoZone | None:
    """Fast O(1) lookup of the Spatial Biome Eco-Zone for a coordinate & biome."""
    if not world.eco_zone_index:
        return None
    sec = sector_for_coord(x, y, world.map_width, world.map_height)
    return world.eco_zone_index.get((sec, biome))


# ------------------------------------------------------------------
# Resource, Flora, and Domestication Modifier Helpers
# ------------------------------------------------------------------
def get_settlement_eco_defense_bonus(world: World, s: Settlement) -> float:
    """Compute Duskwood / Zurkhwood flora defense + Faction domesticated defense bonuses."""
    bonus = 0.0
    zone = get_eco_zone(world, s.x, s.y, s.biome)
    if zone is not None and zone.resource_abundance >= 25.0:
        if s.biome == Biome.FOREST:
            bonus += 1.4  # Duskwood fire-resistant timber
        elif s.biome == Biome.UNDERGROUND:
            bonus += 0.9  # Zurkhwood timber-mushroom reinforcement

    fac = world.factions.get(s.faction_id)
    if fac and fac.domesticated_fauna:
        bonus += min(2.0, sum(DOMESTICATION_CATALOG[d].defense_bonus for d in fac.domesticated_fauna if d in DOMESTICATION_CATALOG))
    return round(bonus, 2)


def has_bluecap_winter_immunity(world: World, s: Settlement) -> bool:
    """Underground Bluecap sporebread flour allows settlements to ignore surface volcanic/Ash Winters."""
    if s.biome != Biome.UNDERGROUND:
        return False
    zone = get_eco_zone(world, s.x, s.y, Biome.UNDERGROUND)
    return zone is not None and zone.resource_abundance >= 20.0


def get_firelichen_research_bonus(world: World, s: Settlement, tech_id: str) -> float:
    """Volcanic Firelichen accelerates alchemy, gunpowder, and metallurgy research."""
    if s.biome != Biome.VOLCANIC:
        return 0.0
    if tech_id not in ("gunpowder", "alchemical_fire", "ironworking", "runic_metallurgy"):
        return 0.0
    zone = get_eco_zone(world, s.x, s.y, Biome.VOLCANIC)
    if zone is not None and zone.resource_abundance >= 25.0:
        return 0.55
    return 0.0


def get_settlement_eco_food_bonus(world: World, s: Settlement, zone: EcoZone | None = None) -> float:
    """Compute biome flora/livestock yield bonuses + Faction domesticated food modifiers."""
    bonus = 0.0
    if zone is None:
        zone = get_eco_zone(world, s.x, s.y, s.biome)
    if zone is not None and zone.resource_abundance >= 25.0:
        scale = clamp(zone.resource_abundance / 75.0, 0.4, 1.15)
        if s.biome == Biome.FOREST:
            bonus += 0.05 * scale  # Silverleaf
        elif s.biome == Biome.TUNDRA:
            bonus += 0.12 * scale  # Knucklehead Trout ivory trade
        elif s.biome == Biome.COASTAL:
            bonus += 0.08 * scale  # Kelp Forests
        elif s.biome == Biome.PLAINS:
            bonus += 0.08 * scale  # Wild Grain

    fac = world.factions.get(s.faction_id)
    if fac and fac.domesticated_fauna:
        bonus += min(0.32, sum(DOMESTICATION_CATALOG[d].food_bonus for d in fac.domesticated_fauna if d in DOMESTICATION_CATALOG))
    return round(bonus, 4)


def get_fleshwart_growth_multiplier(world: World, s: Settlement, zone: EcoZone | None = None) -> float:
    """Plains Fleshwart blooms for 10 years after a MAJOR_BATTLE, boosting post-war recovery."""
    if s.biome != Biome.PLAINS:
        return 1.0
    if zone is None:
        zone = get_eco_zone(world, s.x, s.y, Biome.PLAINS)
    if zone is not None and world.year <= zone.fleshwart_bloom_until:
        return 1.35
    return 1.0


def is_coastal_trade_blocked(world: World, s: Settlement, zone: EcoZone | None = None) -> bool:
    """High-activity Coastal apex predators (Kraken/Sea Serpent/Dragon Turtle) disrupt sea trade."""
    if s.biome != Biome.COASTAL:
        return False
    fac = world.factions.get(s.faction_id)
    if fac and "dragon_turtle_barges" in fac.domesticated_fauna:
        return False
    if zone is None:
        zone = get_eco_zone(world, s.x, s.y, Biome.COASTAL)
    return zone is not None and world.year <= zone.trade_blocked_until


def get_faction_domestication_military_bonus(faction: Faction | None) -> float:
    """Permanent military multiplier from Faction domesticated mounts/war-beasts (e.g. Griffon Cavalry, Dragon Riding)."""
    if faction is None or not faction.domesticated_fauna:
        return 0.0
    total = sum(
        DOMESTICATION_CATALOG[d].military_bonus
        for d in faction.domesticated_fauna
        if d in DOMESTICATION_CATALOG
    )
    return round(min(0.60, total), 3)


def trigger_fleshwart_bloom(world: World, settlement: Settlement) -> bool:
    """Trigger a 10-year Fleshwart recovery bloom in the PLAINS Eco-Zone after a MAJOR_BATTLE."""
    zone = get_eco_zone(world, settlement.x, settlement.y, Biome.PLAINS)
    if zone is None:
        return False
    if settlement.biome != Biome.PLAINS and math.hypot(zone.center_x - settlement.x, zone.center_y - settlement.y) > 15.0:
        return False
    zone.fleshwart_bloom_until = max(zone.fleshwart_bloom_until, world.year + 10)
    return True


def deplete_zone_flora_from_disaster(world: World, settlement: Settlement, amount: float = 18.0) -> None:
    """Fires, eruptions, or city sacks degrade local flora abundance, canopy cover, and zone populations."""
    zone = get_eco_zone(world, settlement.x, settlement.y, settlement.biome)
    if zone is None:
        return
    zone.resource_abundance = round(max(0.0, zone.resource_abundance - amount), 1)
    if zone.biome in (Biome.FOREST, Biome.PLAINS):
        zone.canopy_cover = round(max(0.0, zone.canopy_cover - amount * 0.65), 1)
    zone.ecological_stress = round(min(100.0, zone.ecological_stress + amount * 0.55), 1)
    for sp_name in list(zone.species_populations.keys()):
        sp = SPECIES_BY_NAME.get(sp_name)
        if sp is None:
            continue
        if sp.trophic_role == TrophicRole.PRODUCER:
            zone.species_populations[sp_name] = round(max(0.0, zone.species_populations[sp_name] - amount * 0.70), 1)
        elif sp.trophic_role in (TrophicRole.HERBIVORE, TrophicRole.OMNIVORE):
            zone.species_populations[sp_name] = round(max(0.0, zone.species_populations[sp_name] - amount * 0.30), 1)


def apply_climate_shift_to_ecosystems(
    world: World,
    temp_delta: float,
    *,
    cause: str = "Ash Winter Blight",
    emit: EmitFn | None = None,
) -> int:
    """Apply a continent-wide surface temperature shift (e.g., volcanic Ash Winter) to surface EcoZones."""
    affected = 0
    for zone in world.eco_zones.values():
        if zone.biome == Biome.UNDERGROUND:
            continue
        zone.climate_temp_offset = round(clamp(zone.climate_temp_offset + temp_delta, -12.0, 10.0), 2)
        zone.ecological_stress = round(min(100.0, zone.ecological_stress + abs(temp_delta) * 2.2), 1)
        affected += 1
    if emit is not None and affected > 0 and abs(temp_delta) >= 4.5:
        emit(
            "CLIMATE_SHIFT_STRESS",
            6,
            f"ECOLOGICAL CLIMATE SHOCK: {cause} shifted surface temperatures by {temp_delta:+.1f}C "
            f"across {affected} Eco-Zones, stressing sensitive flora and fauna.",
            [],
            None,
        )
    return affected


def apply_disaster_to_ecology(
    world: World,
    settlement: Settlement,
    disaster_kind: str,
    severity: float = 16.0,
) -> None:
    """Apply localized natural disaster impacts (dragonfire, plague, storm) onto a settlement's EcoZone."""
    zone = get_eco_zone(world, settlement.x, settlement.y, settlement.biome)
    if zone is None:
        return
    if disaster_kind == "plague":
        # Plagues strike fauna/herbivores more than flora
        zone.ecological_stress = round(min(100.0, zone.ecological_stress + severity * 0.5), 1)
        for sp_name in list(zone.species_populations.keys()):
            sp = SPECIES_BY_NAME.get(sp_name)
            if sp and sp.category == SpeciesCategory.FAUNA:
                zone.species_populations[sp_name] = round(
                    max(0.0, zone.species_populations[sp_name] - severity * 0.45), 1
                )
    else:
        deplete_zone_flora_from_disaster(world, settlement, amount=severity)


def sync_settlement_eco_defense(world: World, s: Settlement) -> None:
    """Refresh s.eco_defense_bonus from live biome flora and Faction domesticates."""
    s.eco_defense_bonus = get_settlement_eco_defense_bonus(world, s)


# ------------------------------------------------------------------
# Core Yearly / 5-Year Ecology Pipeline
# ------------------------------------------------------------------
def _step_zone_food_web_and_evolution(
    world: World,
    zone: EcoZone,
    bspec: BiomeEcologySpec,
    local_towns: list[Settlement],
    nearby_towns: list[Settlement],
    local_ids: set[int],
    corrupt_cnt: int,
    active_wmz: list[object],
    active_dmz: list[object],
    rng: random.Random,
    emit: EmitFn,
) -> None:
    """Step 4.4 & 4.5: Run bounded food-chain dynamics & 6 ecological evolution pressures per EcoZone (every 5y)."""
    species_pops = zone.species_populations
    if not species_pops:
        return

    # 1. Deforestation pressure (urban/pop timber harvest in FOREST)
    if zone.biome == Biome.FOREST:
        nature_present = any(s.dominant_faith_id == "NATURE" and not s.is_apocalyptic_cult for s in local_towns)
        urban_weight = 0.0
        for s in local_towns:
            urban_weight += s.population / 1800.0
            if s.urban_tier == "City":
                urban_weight += 0.9
            elif s.urban_tier == "Town":
                urban_weight += 0.45
        canopy_regen = 2.9 if nature_present else 1.8
        u_drain = urban_weight * 1.15
        if u_drain > 7.5:
            u_drain = 7.5
        b_drain = corrupt_cnt * 0.4
        if b_drain > 5.0:
            b_drain = 5.0
        prev_canopy = zone.canopy_cover
        new_canopy = prev_canopy + canopy_regen - u_drain - b_drain
        if new_canopy < 5.0:
            new_canopy = 5.0
        elif new_canopy > 100.0:
            new_canopy = 100.0
        zone.canopy_cover = round(new_canopy, 1)
        if prev_canopy >= 35.0 and zone.canopy_cover < 35.0 and (world.year - zone.last_eco_event_year) >= 120:
            zone.last_eco_event_year = world.year
            emit(
                "DEFORESTATION_CRISIS",
                6,
                f"DEFORESTATION CRISIS: Expanding timber harvests around {zone.id.replace('_', ' ')} reduced "
                f"forest canopy to {int(zone.canopy_cover)}%, threatening woodland flora and wildlife!",
                [local_towns[0].ruler_id] if (local_towns and local_towns[0].ruler_id) else [],
                local_towns[0].id if local_towns else None,
            )

    # 2. Climate drift & recovery (gentle multi-century cycle + Ash Winter relaxation)
    if zone.biome != Biome.UNDERGROUND:
        natural_drift = math.sin(world.year / 380.0 + zone.sector_id * 0.7) * 1.6
        zone.climate_temp_offset = round(zone.climate_temp_offset * 0.78 + natural_drift * 0.22, 2)
    eff_temp = zone.mean_temperature + zone.climate_temp_offset

    # 3. Magical Contamination from nearby active Wild/Dead Magic Zones or Spellplague
    magic_pressure = 16.0 if (world.spellplague_until > 0 and world.year <= world.spellplague_until) else 0.0
    zcx, zcy = zone.center_x, zone.center_y
    if active_wmz:
        for wmz in active_wmz:
            dx = zcx - wmz.x  # type: ignore[attr-defined]
            dy = zcy - wmz.y  # type: ignore[attr-defined]
            rad = wmz.radius + 11.0  # type: ignore[attr-defined]
            if dx * dx + dy * dy <= rad * rad:
                magic_pressure += 10.0
    if active_dmz:
        for dmz in active_dmz:
            dx = zcx - dmz.x  # type: ignore[attr-defined]
            dy = zcy - dmz.y  # type: ignore[attr-defined]
            rad = dmz.radius + 11.0  # type: ignore[attr-defined]
            if dx * dx + dy * dy <= rad * rad:
                magic_pressure += 8.0
    prev_contam = zone.magical_contamination
    if magic_pressure > 0.0:
        mc = prev_contam + magic_pressure
        zone.magical_contamination = 100.0 if mc >= 100.0 else round(mc, 1)
    elif prev_contam > 0.0:
        mc = prev_contam - 3.5
        zone.magical_contamination = 0.0 if mc <= 0.0 else round(mc, 1)

    # High magical contamination can trigger arcane-adapted magical creature colonization / surge
    if zone.magical_contamination >= 35.0:
        if "Aether Wisp" not in species_pops:
            species_pops["Aether Wisp"] = 24.0
            zone.species_populations = dict(sorted(species_pops.items()))
            species_pops = zone.species_populations
        else:
            aw = species_pops["Aether Wisp"] + 4.5
            species_pops["Aether Wisp"] = 100.0 if aw >= 100.0 else round(aw, 1)
        if prev_contam < 35.0 and (world.year - zone.last_eco_event_year) >= 140:
            zone.last_eco_event_year = world.year
            emit(
                "MAGICAL_MUTATION",
                6,
                f"ARCANE ECOLOGICAL SHIFT: Magical contamination ({int(zone.magical_contamination)}%) in "
                f"{zone.id.replace('_', ' ')} mutated local habitats, drawing Aether Wisps and arcane fauna!",
                [],
                local_towns[0].id if local_towns else None,
            )

    # 4. Compute ambient hunting load on herbivores/omnivores from populous settlements
    prey_hunt = 0.0
    for s in local_towns:
        h_load = s.population / 2800.0
        if h_load < 0.15:
            h_load = 0.15
        elif h_load > 2.2:
            h_load = 2.2
        prey_hunt += h_load

    # Snapshot current populations so trophic updates are order-independent within the 5y step
    snap = dict(species_pops)
    apex_pops = zone.apex_populations
    extinct = world.extinct_species
    res_profile = zone.resource_profile
    contam_frac = zone.magical_contamination * 0.01
    base_blight = 5.5 if corrupt_cnt * 0.35 > 5.5 else corrupt_cnt * 0.35
    is_forest = zone.biome == Biome.FOREST
    forest_canopy_mod = zone.canopy_cover / 85.0
    if forest_canopy_mod < 0.45:
        forest_canopy_mod = 0.45
    elif forest_canopy_mod > 1.15:
        forest_canopy_mod = 1.15
    z_jitter = (rng.random() - 0.5) * 1.1

    # Precompute grazing & predation pressures from current snapshot
    grazing_on: dict[str, float] = {}
    predation_on: dict[str, float] = {}
    for sp_name, sp_pop in snap.items():
        if sp_pop <= 0.0:
            continue
        sp = SPECIES_BY_NAME.get(sp_name)
        if sp is None:
            continue
        if sp.grazes_on:
            share = (sp_pop * 0.022) / len(sp.grazes_on)
            for target in sp.grazes_on:
                grazing_on[target] = grazing_on.get(target, 0.0) + share
        if sp.preys_on:
            share = (sp_pop * 0.026) / len(sp.preys_on)
            for target in sp.preys_on:
                predation_on[target] = predation_on.get(target, 0.0) + share

    prey_collapsed = False
    predator_starving = False

    for sp_name, pop in snap.items():
        if sp_name in extinct:
            species_pops[sp_name] = 0.0
            continue
        if sp_name in apex_pops:
            apex_val = apex_pops[sp_name]
            if apex_val <= 0.0:
                species_pops[sp_name] = 0.0
                continue
        elif pop <= 0.0:
            continue

        sp = SPECIES_BY_NAME.get(sp_name)
        if sp is None:
            continue

        # Fast inline temperature suitability check (biome/landform/water/elevation already vetted at seeding/migration)
        h = sp.habitat
        if h.temp_min <= eff_temp <= h.temp_max:
            suit = 0.85
        else:
            dt = (h.temp_min - eff_temp) if eff_temp < h.temp_min else (eff_temp - h.temp_max)
            suit = 0.20 if dt >= 12.0 else (0.85 - (dt / 12.0) * 0.65)

        magic_delta = contam_frac * sp.magic_affinity * 4.5
        blight_loss = base_blight * (0.2 if sp.magic_affinity >= 0.7 else 1.0)

        comp_pressure = 0.0
        if sp.competes_with:
            for c in sp.competes_with:
                cp = snap.get(c, 0.0)
                if cp > 0.0:
                    comp_pressure += cp * 0.012

        if sp_name in apex_pops:
            # Canonical apex species: apply bounded prey-availability & climate/magic adjustment;
            # main hunting/extinction step executes right after in update_ecology().
            food_nudge = 0.0
            if sp.preys_on:
                p_sum = 0.0
                p_cnt = 0
                for p in sp.preys_on:
                    if p in snap:
                        p_sum += snap[p]
                        p_cnt += 1
                if p_cnt:
                    avg_prey = p_sum / p_cnt
                    if avg_prey < 22.0:
                        food_nudge = -1.8
                        predator_starving = True
                    elif avg_prey > 55.0:
                        food_nudge = 0.9
            climate_nudge = -1.2 if suit < 0.35 else 0.0
            nv = apex_pops[sp_name] + food_nudge + climate_nudge + magic_delta * 0.35 - comp_pressure * 0.35
            if nv < 0.0:
                nv = 0.0
            elif nv > 100.0:
                nv = 100.0
            apex_pops[sp_name] = round(nv, 1)
            continue

        suit_eff = suit if suit > 0.35 else 0.35
        role = sp.trophic_role
        if role == TrophicRole.PRODUCER:
            res_mod = 1.0
            if sp.depends_on_resources and res_profile:
                avg_r = sum(res_profile.get(r, 0.25) for r in sp.depends_on_resources) / len(sp.depends_on_resources)
                res_mod = 0.75 + avg_r * 0.55
                if res_mod < 0.65:
                    res_mod = 0.65
                elif res_mod > 1.25:
                    res_mod = 1.25
            carrying = 92.0 * suit_eff * res_mod * (forest_canopy_mod if is_forest else 1.0)
            if carrying < 20.0:
                carrying = 20.0
            elif carrying > 100.0:
                carrying = 100.0
            growth = sp.base_regen * suit_eff * (1.0 - pop / carrying)
            new_pop = pop + growth - grazing_on.get(sp_name, 0.0) - blight_loss + magic_delta + z_jitter
            if new_pop < 0.0:
                new_pop = 0.0
            elif new_pop > 100.0:
                new_pop = 100.0
            species_pops[sp_name] = round(new_pop, 1)
        elif role == TrophicRole.HERBIVORE:
            f_sum = 0.0
            f_cnt = 0
            for f in sp.grazes_on:
                if f in snap:
                    f_sum += snap[f]
                    f_cnt += 1
            avg_flora = (f_sum / f_cnt) if f_cnt else zone.resource_abundance
            food_factor = avg_flora / 55.0
            if food_factor < 0.20:
                food_factor = 0.20
            elif food_factor > 1.35:
                food_factor = 1.35
            growth = sp.base_regen * suit_eff * food_factor * (1.0 - pop * 0.01)
            starve = 2.4 if avg_flora < 18.0 else 0.0
            new_pop = pop + growth - starve - predation_on.get(sp_name, 0.0) - comp_pressure - prey_hunt * 0.65 - blight_loss + magic_delta + z_jitter
            if new_pop < 0.0:
                new_pop = 0.0
            elif new_pop > 100.0:
                new_pop = 100.0
            if new_pop < 16.0 and pop >= 16.0:
                prey_collapsed = True
            species_pops[sp_name] = round(new_pop, 1)
        elif role == TrophicRole.OMNIVORE:
            f_sum = 0.0
            f_cnt = 0
            for f in sp.grazes_on:
                if f in snap:
                    f_sum += snap[f]
                    f_cnt += 1
            for f in sp.preys_on:
                if f in snap:
                    f_sum += snap[f]
                    f_cnt += 1
            avg_food = (f_sum / f_cnt) if f_cnt else zone.resource_abundance
            food_factor = avg_food / 50.0
            if food_factor < 0.25:
                food_factor = 0.25
            elif food_factor > 1.30:
                food_factor = 1.30
            growth = sp.base_regen * suit_eff * food_factor * (1.0 - pop * 0.01)
            new_pop = pop + growth - predation_on.get(sp_name, 0.0) * 0.75 - comp_pressure - prey_hunt * 0.45 - blight_loss + magic_delta + z_jitter
            if new_pop < 0.0:
                new_pop = 0.0
            elif new_pop > 100.0:
                new_pop = 100.0
            species_pops[sp_name] = round(new_pop, 1)
        else:  # Non-apex PREDATOR / MAGICAL_CREATURE
            p_sum = 0.0
            p_cnt = 0
            for p in sp.preys_on:
                if p in snap:
                    p_sum += snap[p]
                    p_cnt += 1
            avg_prey = (p_sum / p_cnt) if p_cnt else 45.0
            food_factor = avg_prey / 48.0
            if food_factor < 0.15:
                food_factor = 0.15
            elif food_factor > 1.30:
                food_factor = 1.30
            starve = 2.6 if (p_cnt and avg_prey < 18.0) else 0.0
            if starve > 0.0:
                predator_starving = True
            growth = sp.base_regen * suit_eff * food_factor * (1.0 - pop / 95.0)
            new_pop = pop + growth - starve - comp_pressure - prey_hunt * 0.35 - blight_loss + magic_delta + z_jitter
            if new_pop < 0.0:
                new_pop = 0.0
            elif new_pop > 100.0:
                new_pop = 100.0
            species_pops[sp_name] = round(new_pop, 1)

    if prey_collapsed and predator_starving and (world.year - zone.last_eco_event_year) >= 150:
        zone.last_eco_event_year = world.year
        emit(
            "ECOLOGICAL_CASCADE",
            6,
            f"TROPHIC CASCADE: Collapsing prey populations in {zone.id.replace('_', ' ')} triggered food-chain "
            f"starvation among regional predators!",
            [],
            local_towns[0].id if local_towns else None,
        )

    # 5. Update composite Ecological Stress (0..100) driving cross-zone species migration
    canopy_stress = max(0.0, 60.0 - zone.canopy_cover) * 0.85 if is_forest else 0.0
    climate_stress = max(0.0, abs(zone.climate_temp_offset) - 2.0) * 6.5
    blight_stress = 35.0 if corrupt_cnt * 2.5 > 35.0 else corrupt_cnt * 2.5
    res_stress = max(0.0, 50.0 - zone.resource_abundance) * 1.1
    st_val = canopy_stress + climate_stress + blight_stress + res_stress + zone.magical_contamination * 0.45
    zone.ecological_stress = 100.0 if st_val >= 100.0 else round(st_val, 1)


def _step_ecological_migration(world: World, rng: random.Random, emit: EmitFn) -> None:
    """Step 4.5: Mobile species flee high-stress degraded EcoZones into hospitable neighboring EcoZones."""
    zones = sorted(world.eco_zones.values(), key=lambda z: z.id)
    stressed = sorted(
        (z for z in zones if z.ecological_stress >= 42.0 and z.species_populations),
        key=lambda z: (-z.ecological_stress, z.id),
    )
    if not stressed:
        return

    for src in stressed:
        if rng.random() > 0.35:
            continue
        mobile_cands = [
            (sp_name, pop, SPECIES_BY_NAME[sp_name])
            for sp_name, pop in sorted(src.species_populations.items())
            if pop >= 12.0
            and sp_name not in world.extinct_species
            and sp_name in SPECIES_BY_NAME
            and SPECIES_BY_NAME[sp_name].mobile
        ]
        if not mobile_cands:
            continue
        sp_name, src_pop, sp_spec = rng.choice(mobile_cands)

        # Find best nearby lower-stress EcoZone compatible with sp_spec.habitat
        best_dest: EcoZone | None = None
        best_score = 0.0
        for dst in zones:
            if dst.id == src.id or dst.ecological_stress >= src.ecological_stress - 8.0:
                continue
            dist = math.hypot(dst.center_x - src.center_x, dst.center_y - src.center_y)
            if dist > 28.0:
                continue
            suit = sp_spec.habitat.evaluate_suitability(
                biome=dst.biome.value,
                landform=dst.dominant_landform,
                temperature=dst.mean_temperature + dst.climate_temp_offset,
                rainfall=dst.mean_rainfall,
                humidity=dst.mean_humidity,
                elevation=dst.mean_elevation,
                has_water=dst.has_water,
                has_aquifer=dst.has_aquifer,
                ley_flux=dst.mean_ley_flux,
                resources=dst.resource_profile,
            )
            if suit >= 0.25:
                score = suit * (1.0 - dst.ecological_stress / 120.0)
                if score > best_score:
                    best_score = score
                    best_dest = dst

        if best_dest is None:
            continue

        moved = round(min(src_pop * 0.35, 18.0), 1)
        src.species_populations[sp_name] = round(max(0.0, src_pop - moved), 1)
        if sp_name in src.apex_populations:
            src.apex_populations[sp_name] = src.species_populations[sp_name]
        was_new = sp_name not in best_dest.species_populations
        best_dest.species_populations[sp_name] = round(
            min(100.0, best_dest.species_populations.get(sp_name, 0.0) + moved), 1
        )
        if was_new:
            best_dest.species_populations = dict(sorted(best_dest.species_populations.items()))
        if sp_name in best_dest.apex_populations:
            best_dest.apex_populations[sp_name] = best_dest.species_populations[sp_name]

        if (world.year - src.last_eco_event_year) >= 120:
            src.last_eco_event_year = world.year
            emit(
                "SPECIES_MIGRATION",
                5,
                f"WILDLIFE MIGRATION: Ecological stress ({int(src.ecological_stress)}%) drove {sp_name} "
                f"from {src.id.replace('_', ' ')} to refuge in {best_dest.id.replace('_', ' ')}.",
                [],
                None,
            )
        break


def _step_corpse_bomb_blight(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    destroy_settlement_fn: DestroySettlementFn,
) -> None:
    """CORRUPTED tiles containing Corpse Bomb Fungus can trigger spore plagues in adjacent settlements."""
    if not world.corrupted_tiles:
        return
    corrupted_coords = list(world.corrupted_tiles.keys())
    corrupted_sectors = {
        sector_for_coord(cx, cy, world.map_width, world.map_height) for cx, cy in corrupted_coords
    }
    living = list(world.living_settlements())
    last_global_outbreak = max(
        (st.last_spore_outbreak_year for st in living),
        default=-9999,
    )
    if world.year - last_global_outbreak < 10:
        return
    for s in living:
        if not s.alive:
            continue
        if world.year - s.last_spore_outbreak_year < 35:
            continue
        # Fast bounding check: skip settlements far from corrupted tiles
        sx, sy = s.x, s.y
        s_sec = sector_for_coord(sx, sy, world.map_width, world.map_height)
        if s_sec not in corrupted_sectors:
            # Could still border across sector boundary; check quick bounding box
            if not any(abs(sx - cx) <= 8.0 and abs(sy - cy) <= 8.0 for cx, cy in corrupted_coords):
                continue
        else:
            if not any((sx - cx) ** 2 + (sy - cy) ** 2 <= 64.0 for cx, cy in corrupted_coords):
                continue
        if rng.random() > 0.032:
            continue

        s.last_spore_outbreak_year = world.year
        spec = get_race_spec(s.subrace_id)
        if s.undead_ratio >= 0.85:
            continue
        p_res = spec.resistance("plague") + get_settlement_domain_modifier(world, s, "plague_resistance")
        loss_frac = clamp((0.22 - 0.14 * p_res) * (1.0 - 0.90 * s.undead_ratio) * rng.uniform(0.85, 1.35), 0.02, 0.44)
        dead = max(10, int(s.population * loss_frac))
        s.population = max(0, s.population - dead)
        s.food = round(s.food * 0.78, 1)
        impact = 9 if dead >= 240 or s.population < 30 else 8
        emit(
            "CORPSE_BOMB_OUTBREAK",
            impact,
            f"ABYSSAL SPORE PLAGUE: Corpse Bomb Fungus from adjacent corrupted wastelands erupted in {s.name} "
            f"({spec.subrace}), claiming {dead:,} lives!",
            [s.ruler_id] if s.ruler_id else [],
            s.id,
        )
        if s.population < 20:
            destroy_settlement_fn(s, "a Corpse Bomb Fungus spore plague", 9)
        elif loss_frac >= 0.40 or (loss_frac >= 0.25 and s.population < 160):
            handle_mass_casualty_faith_shock(
                world, s, max(loss_frac, 0.41), "a Corpse Bomb Fungus outbreak", rng, emit
            )


def _sync_unified_dragon_ecology(world: World) -> None:
    """Link Volcanic True Dragons' map-wide population_index directly to world.dragon_population."""
    if "True Dragons" in world.extinct_species:
        world.dragon_population = 0
        return
    volcanic_zones = [z for z in world.eco_zones.values() if z.biome == Biome.VOLCANIC]
    if not volcanic_zones:
        return
    avg_idx = sum(z.apex_populations.get("True Dragons", 0.0) for z in volcanic_zones) / len(volcanic_zones)
    target = max(6, int(round(avg_idx * 0.90)))
    # Smoothly pull world.dragon_population toward ecological carrying level
    world.dragon_population = max(0, int(round(world.dragon_population * 0.65 + target * 0.35)))


def _attempt_domestications(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    recompute_stats_fn: Callable[[Settlement], None],
) -> None:
    """Rulers with high cunning or animal_affinity (>0.75) can domesticate local non-extinct fauna."""
    for s in sorted(world.living_settlements(), key=lambda st: st.id):
        if not s.alive or s.ruler_id is None:
            continue
        ruler = world.characters.get(s.ruler_id)
        if not ruler or not ruler.alive:
            continue
        cunning = ruler.trait("cunning")
        affinity = ruler.trait("animal_affinity")
        if cunning <= 0.75 and affinity <= 0.75:
            continue

        fac = world.factions.get(s.faction_id)
        if not fac or not fac.alive or fac.is_planar:
            continue
        zone = get_eco_zone(world, s.x, s.y, s.biome)
        if zone is None:
            continue
        bspec = ECOLOGY_CONFIG.get(s.biome.value)
        if bspec is None or not bspec.domestications:
            continue

        candidates: list[DomesticationSpec] = []
        for dspec in bspec.domestications:
            if dspec.id in fac.domesticated_fauna:
                continue
            if dspec.species in world.extinct_species:
                continue
            if dspec.kind == "apex":
                if zone.apex_populations.get(dspec.species, 0.0) < 18.0:
                    continue
            else:
                if zone.resource_abundance < 22.0:
                    continue
            candidates.append(dspec)

        if not candidates:
            continue

        chosen = rng.choice(candidates)
        best_stat = max(cunning, affinity)
        # Apex domestication is rarer than livestock herding; Dragon Riding requires tech >= 3.5 or Dragonbond
        if chosen.id == "dragon_riding" and s.tech_level < 3.5 and fac.ruling_house not in world.dragonbond_houses:
            continue
        base_chance = 0.075 if chosen.kind == "livestock" else 0.048
        if chosen.id == "dragon_riding" and fac.ruling_house in world.dragonbond_houses:
            base_chance += 0.045
        stat_mult = 1.0 + (best_stat - 0.75) * 3.0
        chance = clamp(base_chance * stat_mult, 0.02, 0.22)

        if rng.random() > chance:
            continue

        fac.domesticated_fauna.add(chosen.id)
        for fs in world.faction_settlements(fac.id):
            sync_settlement_eco_defense(world, fs)
            recompute_stats_fn(fs)

        bonuses: list[str] = []
        if chosen.military_bonus > 0:
            bonuses.append(f"+{int(chosen.military_bonus * 100)}% military")
        if chosen.food_bonus > 0:
            bonuses.append(f"+{int(chosen.food_bonus * 100)}% food/trade")
        if chosen.defense_bonus > 0:
            bonuses.append(f"+{chosen.defense_bonus:.1f} defense")
        bonus_text = ", ".join(bonuses)
        trait_label = "animal affinity" if affinity >= cunning else "cunning"
        emit(
            "FAUNA_DOMESTICATED",
            8,
            f"DOMESTICATION BREAKTHROUGH: Guided by extraordinary {trait_label}, {ruler.name} of House {ruler.house} "
            f"({fac.name}) pioneered {chosen.label} from native {chosen.species} in {s.name} ({bonus_text})!",
            [ruler.id],
            s.id,
        )


def update_ecology(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    destroy_settlement_fn: DestroySettlementFn,
    recompute_stats_fn: Callable[[Settlement], None],
) -> None:
    """
    Ecology pipeline:
      - Every year: check Abyssal Corpse Bomb Fungus spore outbreaks around corrupted tiles.
      - Every 5 years: update regional flora abundance, tech-driven apex overhunting,
        apex rampages / Kraken trade blockades, map-wide extinction checks, Unified Dragon sync,
        and ruler domestication rolls.
    """
    # Yearly check for Abyssal Corpse Bomb Fungus spore plague
    _step_corpse_bomb_blight(world, rng, emit, destroy_settlement_fn)

    if world.year % 5 != 0 or not world.eco_zones:
        return

    living = world.living_settlements()
    corrupted_by_sector: dict[int, int] = {}
    for cx, cy in world.corrupted_tiles:
        sec = sector_for_coord(cx, cy, world.map_width, world.map_height)
        corrupted_by_sector[sec] = corrupted_by_sector.get(sec, 0) + 1

    # Map settlements into their primary EcoZone for fast O(N) lookups
    towns_by_zone: dict[str, list[Settlement]] = {}
    for s in living:
        z = get_eco_zone(world, s.x, s.y, s.biome)
        if z is not None:
            towns_by_zone.setdefault(z.id, []).append(s)

    # Pre-filter active Wild/Dead Magic Zones once per 5-year tick (avoid O(zones * historical_zones))
    active_wmz = [wmz for wmz in world.wild_magic_zones.values() if wmz.active]
    active_dmz = [dmz for dmz in world.dead_magic_zones.values() if dmz.active]

    # 1. Update every Spatial Eco-Zone's flora abundance & apex populations
    for zid in sorted(world.eco_zones.keys()):
        zone = world.eco_zones[zid]
        bspec = ECOLOGY_CONFIG.get(zone.biome.value)
        if bspec is None:
            continue

        local_towns = towns_by_zone.get(zid, [])
        local_ids = {s.id for s in local_towns}
        zcx, zcy = zone.center_x, zone.center_y
        nearby_towns = [
            s for s in living
            if (s.x - zcx) ** 2 + (s.y - zcy) ** 2 <= 225.0
        ]
        corrupt_cnt = corrupted_by_sector.get(zone.sector_id, 0)

        # (a) Flora / resource abundance update (0..100) — NATURE domain boosts regen & resists blight
        harvest_drain = sum(min(3.5, s.population / 2600.0) for s in local_towns)
        nature_regen = 0.85 if any(s.dominant_faith_id == "NATURE" and not s.is_apocalyptic_cult for s in local_towns) else 0.0
        blight_drain = min(14.0, corrupt_cnt * 0.9) * max(0.55, 1.0 - get_nature_cleansing_bonus(world))
        zone.resource_abundance = round(
            clamp(zone.resource_abundance + bspec.resource_regen + nature_regen - harvest_drain - blight_drain, 0.0, 100.0),
            1,
        )

        # (a2) Phase 4: Food-web trophic dynamics & 6 ecological evolution pressures
        _step_zone_food_web_and_evolution(
            world, zone, bspec, local_towns, nearby_towns, local_ids, corrupt_cnt, active_wmz, active_dmz, rng, emit
        )

        # (b) Apex species dynamics: natural regen, localized tech-driven overhunting, rampages & blockades
        for sp in list(zone.apex_populations.keys()):
            if sp in world.extinct_species:
                zone.apex_populations[sp] = 0.0
                continue

            pop_idx = zone.apex_populations[sp]
            if pop_idx <= 0.0:
                continue

            # Localized tech-driven hunting pressure (distant wild eco-zones serve as natural refuges!)
            hunt_pressure = 0.0
            for s in nearby_towns:
                if s.tech_level < 3.4:
                    continue
                same_zone = s.id in local_ids
                dist_weight = 1.0 if same_zone else 0.25
                tech_power = (s.tech_level - 3.0) * 0.32
                if "ironworking" in s.known_techs:
                    tech_power += 0.35
                if "gunpowder" in s.known_techs:
                    tech_power += 0.85
                if "runic_metallurgy" in s.known_techs:
                    tech_power += 0.65
                if "siege_engineering" in s.known_techs:
                    tech_power += 0.25
                pop_scale = clamp(s.population / 2400.0, 0.30, 1.8)
                hunt_pressure += tech_power * pop_scale * dist_weight

            # Apex resilience differentiation: True Dragons & Krakens endure far longer than terrestrial beasts
            if sp == "True Dragons":
                hunt_pressure *= 0.16
                if world.dragonbond_houses:
                    hunt_pressure += 0.40
            elif sp in ("Kraken", "Dragon Turtle"):
                hunt_pressure *= 0.40
            elif sp in ("Displacer Beast", "Remorhaz", "Umber Hulk"):
                hunt_pressure *= 0.72

            # Abyssal Blight suppresses native fauna
            fauna_blight = min(7.0, corrupt_cnt * 0.45)
            regen = bspec.apex_regen * (1.0 - (pop_idx / 115.0))
            new_pop = clamp(pop_idx + regen - hunt_pressure - fauna_blight + rng.uniform(-0.8, 0.8), 0.0, 100.0)
            if new_pop < 2.0 and (hunt_pressure + fauna_blight) > bspec.apex_regen:
                new_pop = 0.0
            zone.apex_populations[sp] = round(new_pop, 1)
            zone.species_populations[sp] = zone.apex_populations[sp]

            # High apex population (>70): trigger APEX_RAMPAGE or Coastal TRADE_ROUTE_BLOCKED
            if new_pop > 70.0 and local_towns and (world.year - zone.last_rampage_year >= 25):
                if zone.biome == Biome.COASTAL and sp in ("Kraken", "Sea Serpent", "Dragon Turtle"):
                    target = rng.choice(local_towns)
                    tempest_res = get_tempest_kraken_resistance(world, target)
                    if rng.random() < (0.24 * max(0.35, 1.0 - tempest_res)):
                        zone.trade_blocked_until = world.year + 10
                        zone.last_rampage_year = world.year
                        emit(
                            "TRADE_ROUTE_BLOCKED",
                            7,
                            f"MARITIME BLOCKADE: Surging {sp} activity ({int(new_pop)}/100) off {target.name} "
                            f"severed coastal sea lanes for 10 years!",
                            [target.ruler_id] if target.ruler_id else [],
                            target.id,
                        )
                else:
                    target = rng.choice(local_towns)
                    nat_red = get_nature_apex_reduction(world, target)
                    if rng.random() < (0.20 * max(0.40, 1.0 - nat_red)):
                        zone.last_rampage_year = world.year
                        loss = max(8, int(target.population * rng.uniform(0.035, 0.085)))
                        target.population = max(25, target.population - loss)
                        emit(
                            "APEX_RAMPAGE",
                            7,
                            f"APEX RAMPAGE: Overpopulated {sp} ({int(new_pop)}/100) in {zone.id.replace('_', ' ')} "
                            f"raided {target.name}, claiming {loss:,} lives before hunters drove them back.",
                            [target.ruler_id] if target.ruler_id else [],
                            target.id,
                        )

    # 1b. Ecological wildlife migration out of severely stressed zones
    _step_ecological_migration(world, rng, emit)

    # 2. Check Global Extinction across ALL regions of the map (SPECIES_EXTINCT)
    species_max: dict[str, float] = {}
    for zone in world.eco_zones.values():
        for sp, val in zone.apex_populations.items():
            if val > species_max.get(sp, -1.0):
                species_max[sp] = val

    for sp in sorted(species_max.keys()):
        if sp in world.extinct_species:
            continue
        if species_max[sp] <= 0.0:
            world.extinct_species.add(sp)
            impact = 9 if sp in ("True Dragons", "Kraken") else 8
            extra = (
                " The skies fell permanently silent—no Great Dragon Migration will ever burn the continent again."
                if sp == "True Dragons"
                else " Their ecological niche across the continent has fallen permanently empty."
            )
            emit(
                "SPECIES_EXTINCT",
                impact,
                f"SPECIES EXTINCT: Relentless mortal hunting and war drove {sp} to total extinction across "
                f"every region of the map!{extra}",
                [],
                None,
            )

    # 3. Sync Unified Dragon Ecology (Volcanic True Dragons -> world.dragon_population)
    _sync_unified_dragon_ecology(world)

    # 4. Domestication & Mounts checks
    _attempt_domestications(world, rng, emit, recompute_stats_fn)

    # 5. Refresh derived ecological defense modifiers on living settlements
    for s in living:
        prev_def = s.eco_defense_bonus
        sync_settlement_eco_defense(world, s)
        if s.eco_defense_bonus != prev_def:
            recompute_stats_fn(s)
