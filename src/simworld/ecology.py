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
    sx = min(2, max(0, int((x / max(1, width)) * 3)))
    sy = min(2, max(0, int((y / max(1, height)) * 3)))
    return sy * 3 + sx


def initialize_eco_zones(world: World, rng: random.Random) -> None:
    """Partition the 60x60 WorldMap into ~24-36 deterministic Spatial Biome Eco-Zones."""
    world.eco_zones.clear()
    world.eco_zone_index.clear()
    world.extinct_species.clear()
    wm = world.world_map
    if wm is None:
        return

    buckets: dict[tuple[int, Biome], list[tuple[int, int]]] = {}
    for tile in wm.tiles:
        if tile.biome not in NATURAL_BIOMES:
            continue
        sec = sector_for_coord(tile.x, tile.y, wm.width, wm.height)
        buckets.setdefault((sec, tile.biome), []).append((tile.x, tile.y))

    for (sec, biome), coords in sorted(buckets.items(), key=lambda kv: (kv[0][0], kv[0][1].value)):
        if len(coords) < 4:
            continue
        spec = ECOLOGY_CONFIG.get(biome.value)
        if spec is None:
            continue
        cx = sum(p[0] for p in coords) / len(coords)
        cy = sum(p[1] for p in coords) / len(coords)
        zid = f"{SECTOR_LABELS[sec]}_{biome.value}"
        apex_pops: dict[str, float] = {}
        for sp in spec.apex:
            if sp == "True Dragons":
                apex_pops[sp] = round(rng.uniform(72.0, 88.0), 1)
            else:
                apex_pops[sp] = round(rng.uniform(56.0, 82.0), 1)
        world.eco_zones[zid] = EcoZone(
            id=zid,
            sector_id=sec,
            biome=biome,
            center_x=round(cx, 2),
            center_y=round(cy, 2),
            tile_count=len(coords),
            resource_abundance=round(rng.uniform(68.0, 90.0), 1),
            apex_populations=apex_pops,
        )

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
        world.eco_zones[zid] = EcoZone(
            id=zid,
            sector_id=sec,
            biome=biome,
            center_x=round(cx, 2),
            center_y=round(cy, 2),
            tile_count=len(tiles),
            resource_abundance=round(rng.uniform(68.0, 88.0), 1),
            apex_populations={sp: round(rng.uniform(58.0, 80.0), 1) for sp in spec.apex},
        )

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
    """Fires, eruptions, or city sacks degrade local flora abundance (e.g., burning Duskwood forests)."""
    zone = get_eco_zone(world, settlement.x, settlement.y, settlement.biome)
    if zone is None:
        return
    zone.resource_abundance = round(max(0.0, zone.resource_abundance - amount), 1)


def sync_settlement_eco_defense(world: World, s: Settlement) -> None:
    """Refresh s.eco_defense_bonus from live biome flora and Faction domesticates."""
    s.eco_defense_bonus = get_settlement_eco_defense_bonus(world, s)


# ------------------------------------------------------------------
# Core Yearly / 5-Year Ecology Pipeline
# ------------------------------------------------------------------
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
    for s in list(world.living_settlements()):
        if not s.alive:
            continue
        if world.year - s.last_spore_outbreak_year < 22:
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
        if rng.random() > 0.055:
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
                hunt_pressure *= 0.22
                if world.dragonbond_houses:
                    hunt_pressure += 0.45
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
