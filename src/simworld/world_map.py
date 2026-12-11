"""Deterministic 2D Geography Engine (60x60): Elevation, Landforms, D8 Hydrology, Climate, Ecological Biomes, 9 Resources & Canon Pins."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from simworld.models import Biome
from simworld.races import get_race_spec


class Landform(str, Enum):
    """Primary geomorphological terrain categories (Step 3.1)."""

    OCEAN = "OCEAN"
    MOUNTAIN = "MOUNTAIN"
    HILL = "HILL"
    PLAIN = "PLAIN"
    VALLEY = "VALLEY"
    PLATEAU = "PLATEAU"
    BASIN = "BASIN"


RESOURCE_TYPES: tuple[str, ...] = (
    "iron",
    "copper",
    "gold",
    "silver",
    "coal",
    "precious_stones",
    "magical_minerals",
    "timber",
    "fertile_soil",
)

_HABITAT_FITNESS_CACHE: dict[tuple[str, Biome], float] = {}


@dataclass(frozen=True, slots=True)
class BiomeProfile:
    biome: Biome
    code: str  # 1-char compact serialization code for Year-0 export
    base_food_yield: float
    base_defense: float
    mineral_richness: float
    disaster_risk: float
    carrying_capacity: int
    habitable: bool = True
    is_danger_zone: bool = False


BIOME_PROFILES: dict[Biome, BiomeProfile] = {
    Biome.OCEAN: BiomeProfile(Biome.OCEAN, "~", 0.0, 0.0, 0.0, 0.0, 0, habitable=False, is_danger_zone=False),
    Biome.PLAINS: BiomeProfile(Biome.PLAINS, ".", 1.12, 1.0, 0.85, 0.04, 2300, habitable=True, is_danger_zone=False),
    Biome.FOREST: BiomeProfile(Biome.FOREST, "F", 1.04, 2.4, 0.80, 0.05, 2100, habitable=True, is_danger_zone=False),
    Biome.VOLCANIC: BiomeProfile(Biome.VOLCANIC, "V", 0.78, 2.0, 2.40, 0.14, 1800, habitable=True, is_danger_zone=True),
    Biome.TUNDRA: BiomeProfile(Biome.TUNDRA, "T", 0.72, 1.5, 1.25, 0.11, 1600, habitable=True, is_danger_zone=False),
    Biome.COASTAL: BiomeProfile(Biome.COASTAL, "C", 1.32, 1.2, 0.85, 0.09, 2550, habitable=True, is_danger_zone=False),
    Biome.UNDERGROUND: BiomeProfile(Biome.UNDERGROUND, "U", 0.86, 3.6, 1.95, 0.03, 1480, habitable=True, is_danger_zone=False),
    Biome.CORRUPTED_WASTELAND: BiomeProfile(Biome.CORRUPTED_WASTELAND, "X", 0.28, 0.8, 1.40, 0.22, 1100, habitable=True, is_danger_zone=True),
}

CODE_TO_BIOME: dict[str, Biome] = {p.code: p.biome for p in BIOME_PROFILES.values()}
BIOME_LEGEND: dict[str, str] = {p.code: p.biome.value for p in BIOME_PROFILES.values()}


@dataclass(slots=True)
class CanonGeographyPin:
    """Locked canonical geographic feature constraint respected by procedural map generation (Step 3.6)."""

    id: str
    name: str
    x: int
    y: int
    radius: int = 2
    biome: str | None = None
    landform: str | None = None
    min_elevation: float | None = None
    max_elevation: float | None = None
    lock_biome: bool = True
    ensure_resources: dict[str, float] = field(default_factory=dict)

    @classmethod
    def from_any(cls, raw: CanonGeographyPin | dict[str, Any]) -> CanonGeographyPin:
        if isinstance(raw, CanonGeographyPin):
            return raw
        return cls(
            id=str(raw["id"]),
            name=str(raw.get("name", raw["id"])),
            x=int(raw["x"]),
            y=int(raw["y"]),
            radius=int(raw.get("radius", 2)),
            biome=str(raw["biome"]) if raw.get("biome") else None,
            landform=str(raw["landform"]) if raw.get("landform") else None,
            min_elevation=float(raw["min_elevation"]) if raw.get("min_elevation") is not None else None,
            max_elevation=float(raw["max_elevation"]) if raw.get("max_elevation") is not None else None,
            lock_biome=bool(raw.get("lock_biome", True)),
            ensure_resources={str(k): float(v) for k, v in dict(raw.get("ensure_resources", {})).items()},
        )


@dataclass(slots=True)
class River:
    """Elevation-following river system traced downhill from headwaters to ocean or basin lake (Step 3.2)."""

    id: int
    name: str
    source: tuple[int, int]
    mouth: tuple[int, int]
    points: list[tuple[int, int]]
    length: int
    discharge: float
    watershed_id: int
    has_delta: bool = False


@dataclass(slots=True)
class Lake:
    """Inland depression or basin lake with optional spillway outlet (Step 3.2)."""

    id: int
    name: str
    center: tuple[int, int]
    tiles: list[tuple[int, int]]
    elevation: float
    is_basin_lake: bool = True
    outlet_river_id: int | None = None


@dataclass(slots=True)
class Watershed:
    """Drainage basin grouping all land tiles flowing to a shared ocean mouth or endorheic basin."""

    id: int
    name: str
    outlet: tuple[int, int]
    tile_count: int
    river_ids: list[int] = field(default_factory=list)
    mean_elevation: float = 0.45


@dataclass(slots=True)
class RiverDelta:
    """Fertile alluvial river mouth fan where a major river meets the sea."""

    id: int
    name: str
    river_id: int
    mouth: tuple[int, int]
    tiles: list[tuple[int, int]]
    fertility_bonus: float = 0.22


@dataclass(slots=True)
class UndergroundWaterSystem:
    """Subterranean aquifer / karst water network linking underground caverns and surface springs."""

    id: int
    name: str
    tiles: list[tuple[int, int]]
    spring_tiles: list[tuple[int, int]]
    depth_tier: int = 1
    connected_caverns: int = 0


@dataclass(slots=True)
class MapTile:
    x: int
    y: int
    biome: Biome
    base_food_yield: float
    base_defense: float
    mineral_richness: float
    disaster_risk: float
    carrying_capacity: int
    is_danger_zone: bool
    buried_techs: set[str] = field(default_factory=set)
    # Phase 3: Elevation & Landform (Step 3.1)
    elevation: float = 0.35
    slope: float = 0.0
    landform: Landform = Landform.PLAIN
    sub_biome: str = "Rolling Grasslands"
    # Phase 3: Hydrology (Step 3.2)
    watershed_id: int | None = None
    river_id: int | None = None
    is_lake: bool = False
    is_delta: bool = False
    water_flow: float = 0.0
    aquifer_id: int | None = None
    has_underground_water: bool = False
    # Phase 3: Climate (Step 3.3)
    temperature: float = 15.0
    rainfall: float = 0.5
    humidity: float = 0.5
    seasonal_variation: float = 0.35
    wind_dx: float = 1.0
    wind_dy: float = 0.0
    # Phase 3: Natural Resources & Canon Geography (Steps 3.5 & 3.6)
    resources: dict[str, float] = field(default_factory=dict)
    canon_feature_id: str | None = None
    # Advanced World Simulation: landmass label (0 = ocean)
    continent_id: int = 0

    @property
    def habitable(self) -> bool:
        return self.biome != Biome.OCEAN


@dataclass(slots=True)
class Continent:
    """A 4-connected landmass labelled after biome classification."""

    id: int
    name: str
    tile_count: int
    centroid_x: float
    centroid_y: float
    is_islet: bool = False


@dataclass(slots=True)
class SeaLane:
    """Shortest open-ocean passage between two continents' coasts (a < b)."""

    a: int
    b: int
    distance: float
    port_a: tuple[int, int]
    port_b: tuple[int, int]
    waypoints: list[tuple[int, int]] = field(default_factory=list)


_RIVER_PREFIXES: tuple[str, ...] = (
    "Silver", "Amber", "Storm", "Sun", "Frost", "Elder", "Iron", "Whisper",
    "Ashen", "Emerald", "Star", "Crown", "Rime", "Cinder", "Gilded", "Clear",
)
_RIVER_SUFFIXES: tuple[str, ...] = ("water", "run", "flow", "stream", "tide", "wash", "brook", "mere")
_LAKE_NAMES: tuple[str, ...] = (
    "Mirror Tarn", "Starfall Basin", "Whispering Mere", "Glasswater Lake",
    "Frosthollow Loch", "Sunken Caldera Mere", "Emerald Basin", "Silverfen Lake",
)
_AQUIFER_NAMES: tuple[str, ...] = (
    "The Deepwell Karst", "Underdark Sunless River", "The Mithril Spring-Vein", "Abyssal Aquifer",
)


_CONT_CHARS = "0123456789abcdefghijklmnopqrstuvwxyz"
_LANDFORM_CHARS = {"OCEAN": "O", "MOUNTAIN": "M", "HILL": "H", "PLAIN": "P", "VALLEY": "V", "PLATEAU": "T", "BASIN": "B"}


def _clamp(val: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, val))


def _hash2d(ix: int, iy: int, seed: int) -> float:
    """Fast deterministic integer hash returning [0.0, 1.0]."""
    n = (ix * 374761393 + iy * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n = n ^ (n >> 16)
    return (n & 0xFFFFFF) / 16777215.0


def _smoothstep(t: float) -> float:
    return t * t * (3.0 - 2.0 * t)


def _value_noise(x: float, y: float, seed: int) -> float:
    ix = math.floor(x)
    iy = math.floor(y)
    fx = _smoothstep(x - ix)
    fy = _smoothstep(y - iy)
    v00 = _hash2d(ix, iy, seed)
    v10 = _hash2d(ix + 1, iy, seed)
    v01 = _hash2d(ix, iy + 1, seed)
    v11 = _hash2d(ix + 1, iy + 1, seed)
    top = v00 + (v10 - v00) * fx
    bot = v01 + (v11 - v01) * fx
    return top + (bot - top) * fy


def _fbm(x: float, y: float, seed: int, octaves: int = 3) -> float:
    val = 0.0
    amp = 0.55
    freq = 1.0
    norm = 0.0
    for oct_i in range(octaves):
        val += _value_noise(x * freq, y * freq, seed + oct_i * 97) * amp
        norm += amp
        amp *= 0.5
        freq *= 2.05
    return val / norm


def _ridged_fbm(x: float, y: float, seed: int, octaves: int = 3) -> float:
    """Ridged multifractal noise producing sharp tectonic mountain spines."""
    val = 0.0
    amp = 0.55
    freq = 1.0
    norm = 0.0
    for oct_i in range(octaves):
        n = _value_noise(x * freq, y * freq, seed + oct_i * 131)
        ridge = 1.0 - abs(2.0 * n - 1.0)
        val += (ridge * ridge) * amp
        norm += amp
        amp *= 0.5
        freq *= 2.1
    return val / norm


class WorldMap:
    """Deterministic 60x60 2D geography, hydrology, climate, biome, and natural-resource grid."""

    def __init__(
        self,
        width: int,
        height: int,
        seed: int,
        tiles: list[MapTile],
        danger_corridor_x: float,
        *,
        rivers: list[River] | None = None,
        lakes: list[Lake] | None = None,
        watersheds: list[Watershed] | None = None,
        deltas: list[RiverDelta] | None = None,
        underground_waters: list[UndergroundWaterSystem] | None = None,
        canon_pins: list[CanonGeographyPin] | None = None,
        continents: list[Continent] | None = None,
        sea_lanes: list[SeaLane] | None = None,
    ) -> None:
        self.width = width
        self.height = height
        self.seed = seed
        self.tiles = tiles
        self.danger_corridor_x = danger_corridor_x
        self.continents: list[Continent] = list(continents or [])
        self.sea_lanes: list[SeaLane] = list(sea_lanes or [])
        self.rivers: list[River] = list(rivers or [])
        self.lakes: list[Lake] = list(lakes or [])
        self.watersheds: list[Watershed] = list(watersheds or [])
        self.deltas: list[RiverDelta] = list(deltas or [])
        self.underground_waters: list[UndergroundWaterSystem] = list(underground_waters or [])
        self.canon_pins: list[CanonGeographyPin] = list(canon_pins or [])
        self._habitable_by_biome: dict[Biome, list[MapTile]] = {b: [] for b in Biome if b != Biome.OCEAN}
        for t in tiles:
            if t.habitable:
                self._habitable_by_biome[t.biome].append(t)

    def tile_at(self, x: float, y: float) -> MapTile:
        ix = int(round(x))
        iy = int(round(y))
        if ix < 0:
            ix = 0
        elif ix >= self.width:
            ix = self.width - 1
        if iy < 0:
            iy = 0
        elif iy >= self.height:
            iy = self.height - 1
        return self.tiles[iy * self.width + ix]

    def continent_of(self, x: float, y: float) -> int:
        """Continent id at a coordinate (0 = open ocean)."""
        return self.tile_at(x, y).continent_id

    def continent_by_id(self, cid: int) -> Continent | None:
        return next((c for c in self.continents if c.id == cid), None)

    def lane_between(self, a: int, b: int) -> SeaLane | None:
        lo, hi = (a, b) if a < b else (b, a)
        return next((ln for ln in self.sea_lanes if ln.a == lo and ln.b == hi), None)

    def biome_distribution(self) -> dict[str, int]:
        counts: dict[str, int] = {b.value: 0 for b in Biome}
        for t in self.tiles:
            counts[t.biome.value] += 1
        return counts

    def landform_distribution(self) -> dict[str, int]:
        counts: dict[str, int] = {lf.value: 0 for lf in Landform}
        for t in self.tiles:
            counts[t.landform.value] += 1
        return counts

    def sub_biome_distribution(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for t in self.tiles:
            counts[t.sub_biome] = counts.get(t.sub_biome, 0) + 1
        return dict(sorted(counts.items()))

    def resource_summary(self) -> dict[str, dict[str, float | int]]:
        """Aggregate deposit tile counts and average richness for each of the 9 natural resources."""
        summary: dict[str, dict[str, float | int]] = {}
        for rtype in RESOURCE_TYPES:
            vals = [t.resources[rtype] for t in self.tiles if rtype in t.resources]
            summary[rtype] = {
                "tiles": len(vals),
                "avgRichness": round(sum(vals) / len(vals), 3) if vals else 0.0,
                "maxRichness": round(max(vals), 3) if vals else 0.0,
            }
        return summary

    def climate_summary(self) -> dict[str, float]:
        """Compute aggregate land climate statistics."""
        land = [t for t in self.tiles if t.habitable]
        if not land:
            return {"avgTemperature": 0.0, "avgRainfall": 0.0, "avgHumidity": 0.0, "avgSeasonalVariation": 0.0}
        n = float(len(land))
        return {
            "avgTemperature": round(sum(t.temperature for t in land) / n, 2),
            "minTemperature": round(min(t.temperature for t in land), 2),
            "maxTemperature": round(max(t.temperature for t in land), 2),
            "avgRainfall": round(sum(t.rainfall for t in land) / n, 3),
            "avgHumidity": round(sum(t.humidity for t in land) / n, 3),
            "avgSeasonalVariation": round(sum(t.seasonal_variation for t in land) / n, 3),
        }

    def compute_habitat_fitness(self, subrace_id: str, tile: MapTile) -> float:
        """
        Compute habitat fitness score (~0.62 to 1.48) linking race/sub-race synergy to the 2D biome tile.
        Drives food yield, population growth, and smart expansion/relocation priorities.
        """
        biome = tile.biome
        cache_key = (subrace_id, biome)
        cached = _HABITAT_FITNESS_CACHE.get(cache_key)
        if cached is not None:
            return cached
        spec = get_race_spec(subrace_id)
        fitness = 1.0

        if biome == Biome.FOREST:
            if spec.has_trait("forest_synergy"):  # Wood Elf
                fitness = 1.45
            elif subrace_id in ("dragonborn_green", "dragonborn_black"):
                fitness = 1.28
            elif biome.value in spec.preferred_biomes:
                fitness = 1.18
            else:
                fitness = 0.96
        elif biome == Biome.VOLCANIC:
            if spec.has_trait("fire_immunity"):  # Red/Gold/Brass Dragonborn
                fitness = 1.42
            elif subrace_id == "mountain_dwarf":
                fitness = 1.32
            elif subrace_id == "half_orc":
                fitness = 1.15
            else:
                fitness = 0.74
        elif biome == Biome.TUNDRA:
            if spec.has_trait("cold_immunity"):  # White/Silver Dragonborn
                fitness = 1.40
            elif subrace_id in ("half_orc", "mountain_dwarf"):
                fitness = 0.96
            else:
                fitness = 0.68
        elif biome == Biome.COASTAL:
            if spec.has_trait("coastal_trade") or subrace_id in (
                "human",
                "lightfoot_halfling",
                "half_elf",
                "dragonborn_blue",
                "dragonborn_bronze",
            ):
                fitness = 1.32
            elif biome.value in spec.preferred_biomes:
                fitness = 1.16
            else:
                fitness = 1.05
        elif biome == Biome.UNDERGROUND:
            if spec.has_trait("subterranean_home"):  # Dark Elf & Mountain Dwarf
                fitness = 1.42
            elif subrace_id == "hill_dwarf":
                fitness = 1.18
            else:
                fitness = 0.72
        elif biome == Biome.PLAINS:
            fitness = 1.15 if "PLAINS" in spec.preferred_biomes else 1.02
        elif biome == Biome.CORRUPTED_WASTELAND:
            fitness = 0.78 if subrace_id == "tiefling" else 0.48

        val = round(fitness, 3)
        _HABITAT_FITNESS_CACHE[cache_key] = val
        return val

    def find_best_expansion_tile(
        self,
        origin_x: float,
        origin_y: float,
        subrace_id: str,
        occupied_coords: list[tuple[float, float]],
        rng: random.Random,
        min_dist: float = 6.0,
        prefer_safe: bool = False,
        maritime_range: bool = False,
        prefer_ruins: bool = False,
        allowed_continents: set[int] | None = None,
        require_coastal: bool = False,
    ) -> MapTile | None:
        """
        Smart race-aware tile selector on the 60x60 grid:
        prioritizes preferred_biomes, Habitat Fitness, rivers/deltas/fertile soil, mineral deposits,
        supports long-range maritime COASTAL routes, and enforces minimum spacing between settlements.
        """
        spec = get_race_spec(subrace_id)
        candidates: list[MapTile] = []

        def _ok(t: MapTile) -> bool:
            return allowed_continents is None or t.continent_id in allowed_continents

        preferred_enums = tuple(Biome(b) for b in spec.preferred_biomes if b in Biome._value2member_map_)
        preferred_set = set(preferred_enums)
        if allowed_continents is None:
            for b in preferred_enums:
                blst = self._habitable_by_biome.get(b)
                if blst:
                    step = max(1, len(blst) // 110)
                    candidates.extend(blst[::step])
            other_cache: dict[frozenset[Biome], list[MapTile]] | None = self.__dict__.get("_other_hab_cache")
            if other_cache is None:
                other_cache = {}
                self.__dict__["_other_hab_cache"] = other_cache
            pkey = frozenset(preferred_set)
            sampled_other = other_cache.get(pkey)
            if sampled_other is None:
                all_hab = [
                    t for b, lst in self._habitable_by_biome.items() if b not in preferred_set for t in lst
                ]
                if all_hab:
                    step = max(1, len(all_hab) // 100)
                    sampled_other = all_hab[::step]
                else:
                    sampled_other = []
                other_cache[pkey] = sampled_other
            if sampled_other:
                candidates.extend(sampled_other)
        else:
            cont_cache: dict[tuple[frozenset[Biome], frozenset[int]], list[MapTile]] | None = self.__dict__.get("_cont_exp_cache")
            if cont_cache is None:
                cont_cache = {}
                self.__dict__["_cont_exp_cache"] = cont_cache
            ckey = (frozenset(preferred_set), frozenset(allowed_continents))
            cached_cands = cont_cache.get(ckey)
            if cached_cands is None:
                by_cb: dict[tuple[int, Biome], list[MapTile]] | None = self.__dict__.get("_hab_by_cont_biome")
                if by_cb is None:
                    by_cb = {}
                    for b, lst in self._habitable_by_biome.items():
                        for tile in lst:
                            by_cb.setdefault((tile.continent_id, b), []).append(tile)
                    self.__dict__["_hab_by_cont_biome"] = by_cb
                built: list[MapTile] = []
                for b in preferred_enums:
                    blst: list[MapTile] = []
                    for cid in allowed_continents:
                        sub = by_cb.get((cid, b))
                        if sub:
                            blst.extend(sub)
                    if blst:
                        step = max(1, len(blst) // 110)
                        built.extend(blst[::step])
                all_hab: list[MapTile] = []
                for b in self._habitable_by_biome:
                    if b in preferred_set:
                        continue
                    for cid in allowed_continents:
                        sub = by_cb.get((cid, b))
                        if sub:
                            all_hab.extend(sub)
                if all_hab:
                    step = max(1, len(all_hab) // 100)
                    built.extend(all_hab[::step])
                cont_cache[ckey] = built
                cached_cands = built
            if cached_cands:
                candidates.extend(cached_cands)

        if not candidates:
            return None

        fitness_by_biome: dict[Biome, float] = {}
        for b, blst in self._habitable_by_biome.items():
            if blst:
                fitness_by_biome[b] = self.compute_habitat_fitness(subrace_id, blst[0])

        pref_set = set(spec.preferred_biomes)
        min_dist_sq = min_dist * min_dist

        scored: list[tuple[float, MapTile]] = []
        for t in candidates:
            if t.biome == Biome.OCEAN or t.carrying_capacity <= 0:
                continue
            if allowed_continents is not None and t.continent_id not in allowed_continents:
                continue
            if require_coastal and t.biome != Biome.COASTAL:
                continue
            if prefer_safe and (t.is_danger_zone or t.biome == Biome.VOLCANIC):
                continue
            tx = t.x
            ty = t.y
            too_close = False
            nearest_sq = 1e9
            for ox, oy in occupied_coords:
                dx = tx - ox
                dy = ty - oy
                d2 = dx * dx + dy * dy
                if d2 < min_dist_sq:
                    too_close = True
                    break
                if d2 < nearest_sq:
                    nearest_sq = d2
            if too_close:
                continue

            fitness = fitness_by_biome.get(t.biome, 1.0)
            dist = math.hypot(tx - origin_x, ty - origin_y)
            if maritime_range and t.biome == Biome.COASTAL:
                dist_factor = 1.15 / (1.0 + dist / 45.0)
            else:
                dist_factor = 1.0 / (1.0 + dist / 18.0)

            lf = t.landform.value if hasattr(t.landform, "value") else str(t.landform)
            pref_bonus = 0.70 if t.biome.value in pref_set else 0.0
            ruin_bonus = 0.55 if (prefer_ruins and t.buried_techs) else 0.0

            # Phase 5 (Step 5.1): 6-factor placement weighting (water, fertile land, resources, trade, terrain, defense)
            water_bonus = 0.22 if (t.river_id is not None or t.is_delta or t.is_lake) else (0.14 if t.has_underground_water else 0.0)
            fertile_bonus = 0.18 * t.resources.get("fertile_soil", 0.0)
            resource_bonus = 0.16 * t.mineral_richness + 0.08 * max(
                t.resources.get("iron", 0.0),
                t.resources.get("timber", 0.0),
                t.resources.get("gold", 0.0),
                t.resources.get("magical_minerals", 0.0),
            )
            trade_bonus = (
                (0.16 if t.biome == Biome.COASTAL else 0.0)
                + (0.14 if t.is_delta else (0.09 if t.river_id is not None else 0.0))
                + (0.08 if (49.0 <= nearest_sq <= 484.0) else 0.0)
            )
            terrain_bonus = (
                0.10 if lf in ("VALLEY", "PLAIN", "BASIN")
                else (0.12 if (lf in ("HILL", "PLATEAU", "MOUNTAIN") and spec.race in ("Dwarf", "Dragonborn")) else 0.02)
            )
            defense_bonus = 0.06 * min(4.0, t.base_defense) + (0.08 if lf in ("HILL", "PLATEAU", "MOUNTAIN") else 0.0)

            score = (
                fitness * 1.4
                + pref_bonus
                + dist_factor * 0.9
                + ruin_bonus
                + water_bonus
                + fertile_bonus
                + resource_bonus
                + trade_bonus
                + terrain_bonus
                + defense_bonus
                + rng.uniform(0.0, 0.25)
            )
            scored.append((score, t))

        if not scored:
            return None

        scored.sort(key=lambda pair: pair[0], reverse=True)
        top_k = scored[: min(5, len(scored))]
        return rng.choice(top_k)[1]

    def to_compact_dict(self) -> dict[str, object]:
        """Compact Year-0 export for SQLite metadata & Web Visualizer (100% backward compatible)."""
        rows: list[str] = []
        for y in range(self.height):
            start = y * self.width
            rows.append("".join(BIOME_PROFILES[self.tiles[start + x].biome].code for x in range(self.width)))
        return {
            "width": self.width,
            "height": self.height,
            "dangerCorridorX": self.danger_corridor_x,
            "legend": BIOME_LEGEND,
            "rows": rows,
            "continentRows": [
                "".join(_CONT_CHARS[min(35, self.tiles[y * self.width + x].continent_id)] for x in range(self.width))
                for y in range(self.height)
            ],
            "continents": [
                {
                    "id": c.id,
                    "name": c.name,
                    "tileCount": c.tile_count,
                    "centroid": [round(c.centroid_x, 1), round(c.centroid_y, 1)],
                    "isIslet": c.is_islet,
                }
                for c in self.continents
            ],
            # Relief for the web atlas: elevation 0..1 quantized to one base-36 char, landform as one letter.
            "elevationRows": [
                "".join(
                    _CONT_CHARS[max(0, min(35, int(round(self.tiles[y * self.width + x].elevation * 35))))]
                    for x in range(self.width)
                )
                for y in range(self.height)
            ],
            "landformRows": [
                "".join(_LANDFORM_CHARS.get(getattr(self.tiles[y * self.width + x].landform, "value", ""), "P") for x in range(self.width))
                for y in range(self.height)
            ],
            "seaLanes": [
                {
                    "a": ln.a,
                    "b": ln.b,
                    "distance": round(ln.distance, 1),
                    "portA": list(ln.port_a),
                    "portB": list(ln.port_b),
                    "waypoints": [list(p) for p in ln.waypoints],
                }
                for ln in self.sea_lanes
            ],
            "rivers": [
                {
                    "id": r.id,
                    "name": r.name,
                    "source": list(r.source),
                    "mouth": list(r.mouth),
                    "length": r.length,
                    "discharge": round(r.discharge, 2),
                    "hasDelta": r.has_delta,
                    "points": [list(pt) for pt in r.points],
                }
                for r in self.rivers
            ],
            "lakes": [
                {
                    "id": lk.id,
                    "name": lk.name,
                    "center": list(lk.center),
                    "tileCount": len(lk.tiles),
                    "elevation": round(lk.elevation, 3),
                }
                for lk in self.lakes
            ],
            "deltas": [
                {
                    "id": dt.id,
                    "name": dt.name,
                    "riverId": dt.river_id,
                    "mouth": list(dt.mouth),
                    "tileCount": len(dt.tiles),
                }
                for dt in self.deltas
            ],
            "watershedCount": len(self.watersheds),
            "aquiferCount": len(self.underground_waters),
            "climateSummary": self.climate_summary(),
            "resourceSummary": self.resource_summary(),
            "landformDistribution": self.landform_distribution(),
            "canonFeatures": [
                {"id": p.id, "name": p.name, "x": p.x, "y": p.y, "radius": p.radius, "biome": p.biome}
                for p in self.canon_pins
            ],
        }

    def render_ascii(
        self,
        settlement_coords: list[tuple[float, float]] | None = None,
        step_x: int = 1,
        step_y: int = 2,
    ) -> str:
        """Render a compact ASCII terrain map in the terminal (* marks active settlements)."""
        occ: set[tuple[int, int]] = set()
        if settlement_coords:
            for sx, sy in settlement_coords:
                gx = int(round(sx)) // step_x
                gy = int(round(sy)) // step_y
                occ.add((gx, gy))

        lines: list[str] = []
        for gy, y in enumerate(range(0, self.height, step_y)):
            row_chars: list[str] = []
            for gx, x in enumerate(range(0, self.width, step_x)):
                if (gx, gy) in occ:
                    row_chars.append("*")
                else:
                    row_chars.append(BIOME_PROFILES[self.tile_at(x, y).biome].code)
            lines.append("".join(row_chars))
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Phase 3: 6-Stage Geography Generation Pipeline
# ---------------------------------------------------------------------------

_NEIGHBORS_8: tuple[tuple[int, int], ...] = (
    (-1, -1), (0, -1), (1, -1),
    (-1, 0),           (1, 0),
    (-1, 1),  (0, 1),  (1, 1),
)
_NEIGHBORS_4: tuple[tuple[int, int], ...] = ((0, -1), (0, 1), (-1, 0), (1, 0))


def _build_canon_mask(
    width: int,
    height: int,
    pins: list[CanonGeographyPin],
) -> dict[tuple[int, int], CanonGeographyPin]:
    """Map every (x, y) covered by a CanonGeographyPin to its governing pin (center takes precedence)."""
    locked: dict[tuple[int, int], CanonGeographyPin] = {}
    for pin in pins:
        r_sq = pin.radius * pin.radius
        for y in range(max(2, pin.y - pin.radius), min(height - 2, pin.y + pin.radius + 1)):
            for x in range(max(2, pin.x - pin.radius), min(width - 2, pin.x + pin.radius + 1)):
                if (x - pin.x) ** 2 + (y - pin.y) ** 2 <= r_sq:
                    locked.setdefault((x, y), pin)
    # Guarantee pin exact centers always map to their own pin
    for pin in pins:
        cx = max(2, min(width - 3, pin.x))
        cy = max(2, min(height - 3, pin.y))
        locked[(cx, cy)] = pin
    return locked


# A landmass is an ellipse (cx, cy, rx, ry) in normalized [-1, 1] map space.
# Its coastline sits near radial distance ~0.78 from the centre. plan[0] is always the canon
# "Shattered Continent" so its pins (west landing shore, eastern dragon spine) stay on it.
_Ellipse = tuple[float, float, float, float]

# (cx, cy, rx, ry) for secondary continents, filled in this order as the map grows.
_SECONDARY_SLOTS: tuple[_Ellipse, ...] = (
    (0.62, -0.68, 0.44, 0.28),   # north-east
    (0.60, 0.70, 0.42, 0.28),    # south-east
    (-0.50, 0.80, 0.46, 0.24),   # south-west
    (-0.52, -0.80, 0.44, 0.22),  # north-west
    (0.84, 0.04, 0.34, 0.42),    # far east
    (-0.84, 0.06, 0.30, 0.42),   # far west
)
_MAIN_ELLIPSE: _Ellipse = (-0.16, 0.02, 0.86, 0.64)
_SUPERCONTINENT_MAIN: _Ellipse = (-0.08, 0.02, 1.06, 0.82)
_SUPERCONTINENT_OUTER: _Ellipse = (0.76, -0.66, 0.34, 0.26)

_CONTINENT_NAMES: tuple[str, ...] = (
    "Veyra", "Thalassar", "Korran", "Ashmere", "Sunward Reach", "Dunmoor",
    "Ostrava", "Isenhal", "Calderon", "Mirefall", "Zephyria", "Harrowgate",
)


def _ellipse_radial(e: _Ellipse, nx: float, ny: float) -> float:
    return math.hypot((nx - e[0]) / e[2], (ny - e[1]) / e[3])


def _ellipses_clear(a: _Ellipse, b: _Ellipse, k: float) -> bool:
    """True if the k-scaled contours of both ellipses do not intersect (sampled)."""
    for src, dst in ((a, b), (b, a)):
        for i in range(24):
            t = i * math.pi / 12.0
            px = src[0] + src[2] * k * math.cos(t)
            py = src[1] + src[3] * k * math.sin(t)
            if _ellipse_radial(dst, px, py) < k:
                return False
    return True


def _landmass_plan(seed: int, width: int, profile: str = "BALANCED") -> list[_Ellipse]:
    """Deterministic multi-continent layout: main canon continent first, then secondary landmasses."""
    rng = random.Random((seed * 2654435761 + 0x6C0A7) & 0xFFFFFFFF)
    if profile == "SUPERCONTINENT":
        j = 1.0 + rng.uniform(-0.04, 0.06)
        plan: list[_Ellipse] = [
            (
                _SUPERCONTINENT_MAIN[0] + rng.uniform(-0.04, 0.04),
                _SUPERCONTINENT_MAIN[1] + rng.uniform(-0.04, 0.04),
                _SUPERCONTINENT_MAIN[2] * j,
                _SUPERCONTINENT_MAIN[3] * j,
            )
        ]
        # Add 1 distant secondary landmass so maritime exploration still has a target
        cx, cy, rx, ry = _SUPERCONTINENT_OUTER
        plan.append((
            cx + rng.uniform(-0.04, 0.04),
            cy + rng.uniform(-0.04, 0.04),
            rx * j,
            ry * j,
        ))
        return plan

    if profile == "ARCHIPELAGO":
        main: _Ellipse = (-0.15, 0.02, 0.58, 0.48)
        plan = [main]
        target = 6 if width <= 48 else (8 if width <= 64 else (10 if width <= 100 else 14))
        for _ in range(500):
            if len(plan) > target:
                break
            cand: _Ellipse = (
                rng.uniform(-0.80, 0.80),
                rng.uniform(-0.78, 0.78),
                rng.uniform(0.17, 0.30),
                rng.uniform(0.14, 0.24),
            )
            if all(_ellipses_clear(cand, e, 1.18) for e in plan):
                plan.append(cand)
        return plan

    count = 2 if width <= 48 else (3 if width <= 64 else (4 if width <= 100 else (5 if width <= 160 else 6)))
    plan = [_MAIN_ELLIPSE]
    for cx, cy, rx, ry in _SECONDARY_SLOTS[:count]:
        j = 1.0 + rng.uniform(-0.08, 0.10)
        plan.append((
            max(-0.85, min(0.85, cx + rng.uniform(-0.05, 0.05))),
            max(-0.85, min(0.85, cy + rng.uniform(-0.04, 0.04))),
            rx * j,
            ry * j,
        ))
    return plan


def _sink_tiny_landmasses(
    elev: list[list[float]],
    width: int,
    height: int,
    sea_level: float,
    min_size: int = 4,
) -> None:
    """Flood-fill land and drown 4-connected specks smaller than min_size (noise islets)."""
    seen = [[False] * width for _ in range(height)]
    for sy in range(height):
        for sx in range(width):
            if seen[sy][sx] or elev[sy][sx] < sea_level:
                continue
            comp = [(sx, sy)]
            seen[sy][sx] = True
            i = 0
            while i < len(comp):
                cx, cy = comp[i]
                i += 1
                for dx, dy in _NEIGHBORS_4:
                    nx2, ny2 = cx + dx, cy + dy
                    if 0 <= nx2 < width and 0 <= ny2 < height and not seen[ny2][nx2] and elev[ny2][nx2] >= sea_level:
                        seen[ny2][nx2] = True
                        comp.append((nx2, ny2))
            if len(comp) < min_size:
                for cx, cy in comp:
                    elev[cy][cx] = round(sea_level - 0.06, 4)


def _generate_elevation_and_landforms(
    seed: int,
    width: int,
    height: int,
    locked: dict[tuple[int, int], CanonGeographyPin],
    plan: list[_Ellipse] | None = None,
) -> tuple[list[list[float]], list[list[float]], list[list[Landform]], list[list[float]], list[list[float]]]:
    """Step 3.1: Generate continuous elevation [0..1], local slope, 7 landforms, volcanic & cavern fields."""
    sea_level = 0.26
    if plan is None:
        plan = _landmass_plan(seed, width)
    elev: list[list[float]] = [[0.0] * width for _ in range(height)]
    volc: list[list[float]] = [[0.0] * width for _ in range(height)]
    cav: list[list[float]] = [[0.0] * width for _ in range(height)]
    plateau_mask: list[list[bool]] = [[False] * width for _ in range(height)]

    map_scale = max(1.0, ((width + height) * 0.5) / 60.0)
    # Keep 60x60 noise frequencies bit-exact while expanding macro wavelength on larger maps (120..240)
    freq_div = 1.0 if map_scale <= 1.0 else (map_scale ** 0.72)
    f_base = 0.082 / freq_div
    f_ridge = 0.095 / freq_div
    f_plat = 0.075 / freq_div
    f_basin = 0.11 / freq_div
    f_cav = 0.16 / freq_div
    arc_freq = 0.12 / freq_div
    arc_amp = 5.0 * map_scale

    for y in range(height):
        ny = (y / max(1, height - 1)) * 2.0 - 1.0
        lat = abs(ny)
        for x in range(width):
            if x <= 1 or x >= width - 2 or y <= 1 or y >= height - 2:
                elev[y][x] = 0.05
                continue
            nx = (x / max(1, width - 1)) * 2.0 - 1.0
            # Nearest / second-nearest landmass (union of ellipses, with an ocean trench between them)
            radials = sorted(_ellipse_radial(e, nx, ny) for e in plan)
            radial = radials[0]
            r_main = _ellipse_radial(plan[0], nx, ny)
            base_fbm = _fbm(x * f_base, y * f_base, seed + 11, octaves=4)
            if map_scale > 1.0:
                # Subtle fine-scale coastline/relief detail for high-resolution giant maps
                detail = _fbm(x * 0.095, y * 0.095, seed + 211, octaves=2) - 0.5
                base_fbm = _clamp(base_fbm + detail * 0.14, 0.0, 1.0)
            ridge = _ridged_fbm(x * f_ridge + 17.0, y * f_ridge + 9.0, seed + 53, octaves=3)
            plateau_noise = _fbm(x * f_plat + 41.0, y * f_plat + 23.0, seed + 109, octaves=2)
            basin_noise = _fbm(x * f_basin + 5.0, y * f_basin + 37.0, seed + 149, octaves=2)
            cav[y][x] = _fbm(x * f_cav + 7.0, y * f_cav + 19.0, seed + 79, octaves=2)

            # Continental base height
            land_h = base_fbm * 0.62 - (radial ** 2.05) * 0.56 + 0.24
            if len(radials) > 1 and radial > 0.55:
                gap = radials[1] - radials[0]
                if gap < 0.6:
                    land_h -= (0.6 - gap) * 0.75 * min(1.0, (radial - 0.5) / 0.25)

            # Eastern tectonic volcanic spine (around x ~ 0.72 * width), kept on the main continent
            main_affinity = _clamp((1.05 - r_main) / 0.3, 0.0, 1.0)
            east_spine = math.exp(-(((x - width * 0.72) / (width * 0.15)) ** 2.0)) * main_affinity
            # Secondary interior mountain arc (north-central to west-central)
            interior_arc = math.exp(-(((y - height * 0.30 - math.sin(x * arc_freq) * arc_amp) / (height * 0.14)) ** 2.0))
            coast_fade = _clamp((0.98 - radial) / 0.35, 0.0, 1.0)
            mountain_lift = (east_spine * 0.36 + interior_arc * 0.22 * coast_fade) * ridge
            if r_main > 1.05:  # secondary continents get their own central ranges
                mountain_lift += ridge * 0.20 * _clamp(1.0 - radial / 0.8, 0.0, 1.0)

            h = land_h + mountain_lift

            # Carve gentle inland basins where basin_noise dips
            if h >= sea_level + 0.08 and basin_noise < 0.34:
                h -= (0.34 - basin_noise) * 0.38

            # Flat-topped elevated plateaus
            if 0.54 <= h <= 0.71 and plateau_noise > 0.56 and east_spine < 0.45:
                h = 0.58 + (h - 0.54) * 0.28
                plateau_mask[y][x] = True

            elev[y][x] = round(_clamp(h, 0.02, 0.99), 4)
            volc[y][x] = round(east_spine * 0.65 + ridge * 0.42, 4) if lat < 0.82 else 0.0

    min_island_tiles = 4 if map_scale <= 1.0 else max(8, int(round(4.0 * map_scale * map_scale)))
    _sink_tiny_landmasses(elev, width, height, sea_level, min_size=min_island_tiles)

    # Apply Canon Geography elevation floors/ceilings before slope & hydrology!
    for (cx, cy), pin in locked.items():
        cur = elev[cy][cx]
        if pin.biome and pin.biome != "OCEAN" and cur < sea_level + 0.03:
            cur = sea_level + 0.05
        if pin.biome == "OCEAN":
            cur = min(cur, sea_level - 0.08)
        if pin.min_elevation is not None:
            cur = max(cur, pin.min_elevation)
        if pin.max_elevation is not None:
            cur = min(cur, pin.max_elevation)
        elev[cy][cx] = round(_clamp(cur, 0.02, 0.99), 4)
        if pin.biome == "VOLCANIC":
            volc[cy][cx] = max(volc[cy][cx], 0.85)

    # Compute local slope & classify initial Landforms
    slope: list[list[float]] = [[0.0] * width for _ in range(height)]
    landform: list[list[Landform]] = [[Landform.OCEAN] * width for _ in range(height)]

    for y in range(height):
        for x in range(width):
            h = elev[y][x]
            if h < sea_level or x <= 1 or x >= width - 2 or y <= 1 or y >= height - 2:
                landform[y][x] = Landform.OCEAN
                continue

            nb_vals = [
                elev[y + dy][x + dx]
                for dx, dy in _NEIGHBORS_8
                if 0 <= x + dx < width and 0 <= y + dy < height
            ]
            max_diff = max((abs(h - nv) for nv in nb_vals), default=0.0)
            avg_nb = sum(nb_vals) / len(nb_vals) if nb_vals else h
            slope[y][x] = round(max_diff, 4)

            if h >= 0.72:
                landform[y][x] = Landform.MOUNTAIN
            elif h >= 0.54:
                if plateau_mask[y][x] or max_diff <= 0.048:
                    landform[y][x] = Landform.PLATEAU
                else:
                    landform[y][x] = Landform.HILL
            elif avg_nb - h >= 0.022:
                landform[y][x] = Landform.BASIN
            elif avg_nb - h >= 0.008 and max_diff >= 0.035:
                landform[y][x] = Landform.VALLEY
            else:
                landform[y][x] = Landform.PLAIN

    # Guarantee all 6 land landforms have representation on non-locked land tiles
    _ensure_landform_variety(elev, slope, landform, locked, width, height, sea_level)

    # Enforce locked canon landforms
    for (cx, cy), pin in locked.items():
        if pin.landform and pin.landform in Landform._value2member_map_:
            landform[cy][cx] = Landform(pin.landform)

    return elev, slope, landform, volc, cav


def _ensure_landform_variety(
    elev: list[list[float]],
    slope: list[list[float]],
    landform: list[list[Landform]],
    locked: dict[tuple[int, int], CanonGeographyPin],
    width: int,
    height: int,
    sea_level: float,
) -> None:
    counts = {lf: 0 for lf in Landform}
    for y in range(height):
        for x in range(width):
            counts[landform[y][x]] += 1

    land_coords = [
        (x, y)
        for y in range(3, height - 3)
        for x in range(3, width - 3)
        if landform[y][x] != Landform.OCEAN and (x, y) not in locked
    ]
    if not land_coords:
        return

    if counts[Landform.PLATEAU] < 6:
        mid_high = sorted(land_coords, key=lambda c: abs(elev[c[1]][c[0]] - 0.60))
        for cx, cy in mid_high[:8]:
            elev[cy][cx] = max(0.56, min(0.66, elev[cy][cx]))
            landform[cy][cx] = Landform.PLATEAU
            slope[cy][cx] = min(slope[cy][cx], 0.04)

    if counts[Landform.BASIN] < 4:
        inland = sorted(
            land_coords,
            key=lambda c: abs(c[0] - width * 0.45) + abs(c[1] - height * 0.50),
        )
        for cx, cy in inland[:5]:
            elev[cy][cx] = max(sea_level + 0.02, elev[cy][cx] - 0.04)
            landform[cy][cx] = Landform.BASIN

    if counts[Landform.VALLEY] < 6:
        mid_low = sorted(land_coords, key=lambda c: abs(elev[c[1]][c[0]] - 0.42))
        for cx, cy in mid_low[:8]:
            if landform[cy][cx] == Landform.PLAIN:
                landform[cy][cx] = Landform.VALLEY


def _generate_wind_and_rainfall(
    seed: int,
    width: int,
    height: int,
    elev: list[list[float]],
    landform: list[list[Landform]],
) -> tuple[list[list[float]], list[list[float]], list[list[float]]]:
    """Step 3.3a: Latitude prevailing wind vectors + directional moisture advection with orographic rain shadow."""
    wind_dx: list[list[float]] = [[1.0] * width for _ in range(height)]
    wind_dy: list[list[float]] = [[0.0] * width for _ in range(height)]
    rainfall: list[list[float]] = [[0.5] * width for _ in range(height)]

    # 1. Prevailing wind field by latitude band
    for y in range(height):
        ny = (y / max(1, height - 1)) * 2.0 - 1.0  # -1 north .. +1 south
        lat = abs(ny)
        for x in range(width):
            jitter = (_fbm(x * 0.09 + 3.0, y * 0.09 + 11.0, seed + 191, octaves=2) - 0.5) * 0.35
            if lat > 0.68:
                # Polar Easterlies (E -> W)
                dx, dy = -0.92, (0.28 if ny < 0 else -0.28) + jitter
            elif lat >= 0.24:
                # Mid-latitude Westerlies (W -> E)
                dx, dy = 0.94, (-0.18 if ny < 0 else 0.18) + jitter
            else:
                # Equatorial Trade Winds (E -> W converging toward equator)
                dx, dy = -0.88, (-0.25 * ny) + jitter
            mag = math.hypot(dx, dy) or 1.0
            wind_dx[y][x] = round(dx / mag, 3)
            wind_dy[y][x] = round(dy / mag, 3)

    # 2. Directional moisture advection (W->E for Westerlies, E->W for Trade/Polar bands)
    for y in range(height):
        ny = (y / max(1, height - 1)) * 2.0 - 1.0
        lat = abs(ny)
        west_to_east = 0.24 <= lat <= 0.68
        xs = range(width) if west_to_east else range(width - 1, -1, -1)
        moisture = 0.92
        prev_h = 0.10

        for x in xs:
            h = elev[y][x]
            if landform[y][x] == Landform.OCEAN:
                moisture = min(1.0, moisture + 0.35)
                rainfall[y][x] = round(_clamp(0.65 + (1.0 - lat) * 0.25, 0.25, 0.98), 3)
                prev_h = h
                continue

            dh = h - prev_h
            # Windward orographic lift increases precipitation & drains atmospheric moisture
            orographic_lift = max(0.0, dh) * 2.4
            base_noise = _fbm(x * 0.10 + 13.0, y * 0.10 + 7.0, seed + 29, octaves=3)
            lat_bonus = 0.18 * (1.0 - lat)
            local_rain = _clamp(moisture * 0.62 + orographic_lift + base_noise * 0.32 + lat_bonus - 0.12, 0.05, 0.98)
            rainfall[y][x] = round(local_rain, 3)

            # Leeward moisture depletion (rain shadow behind mountains!)
            depletion = 0.018 + max(0.0, dh) * 1.15 + (0.09 if h >= 0.72 else 0.0)
            moisture = _clamp(moisture - depletion, 0.16, 1.0)
            prev_h = h

    return wind_dx, wind_dy, rainfall


def _generate_hydrology(
    seed: int,
    width: int,
    height: int,
    elev: list[list[float]],
    slope: list[list[float]],
    landform: list[list[Landform]],
    rainfall: list[list[float]],
    cav: list[list[float]],
    locked: dict[tuple[int, int], CanonGeographyPin],
) -> tuple[
    list[River],
    list[Lake],
    list[Watershed],
    list[RiverDelta],
    list[UndergroundWaterSystem],
    dict[str, list[list[Any]]],
]:
    """Step 3.2: D8 downhill routing, Basin Lakes, Flow Accumulation, Rivers, Watersheds, Deltas & Aquifers."""
    rng = random.Random((seed ^ 0x5A17B3) & 0xFFFFFFFF)
    downstream: list[list[tuple[int, int] | None]] = [[None] * width for _ in range(height)]
    river_grid: list[list[int | None]] = [[None] * width for _ in range(height)]
    lake_grid: list[list[bool]] = [[False] * width for _ in range(height)]
    delta_grid: list[list[bool]] = [[False] * width for _ in range(height)]
    watershed_grid: list[list[int | None]] = [[None] * width for _ in range(height)]
    aquifer_grid: list[list[int | None]] = [[None] * width for _ in range(height)]
    flow_grid: list[list[float]] = [[0.0] * width for _ in range(height)]

    # 1. D8 steepest downhill neighbor for each land tile
    local_minima: list[tuple[int, int]] = []
    for y in range(1, height - 1):
        for x in range(1, width - 1):
            if landform[y][x] == Landform.OCEAN:
                continue
            h = elev[y][x]
            best_nb: tuple[int, int] | None = None
            best_h = h
            for dx, dy in _NEIGHBORS_8:
                nx, ny = x + dx, y + dy
                nh = elev[ny][nx]
                if nh < best_h - 1e-6:
                    best_h = nh
                    best_nb = (nx, ny)
            downstream[y][x] = best_nb
            if best_nb is None:
                local_minima.append((x, y))

    # 2. Form Basin Lakes at inland local minima (scales with map size; 5 at canonical 60x60)
    map_scale = max(1.0, ((width + height) * 0.5) / 60.0)
    max_lakes = 5 if map_scale <= 1.0 else min(18, int(round(5 * map_scale)))
    lake_spacing_sq = 64 if map_scale <= 1.0 else int(round(64 * map_scale * map_scale * 0.65))
    lake_max_tiles = 4 if map_scale <= 1.0 else min(16, int(round(4 * map_scale)))
    lakes: list[Lake] = []
    lake_id_by_coord: dict[tuple[int, int], int] = {}
    local_minima.sort(key=lambda c: (elev[c[1]][c[0]], c[1], c[0]))

    for mx, my in local_minima:
        if len(lakes) >= max_lakes:
            break
        if (mx, my) in lake_id_by_coord or (mx, my) in locked:
            continue
        # Require reasonable inland spacing from other lakes
        if any((mx - lk.center[0]) ** 2 + (my - lk.center[1]) ** 2 < lake_spacing_sq for lk in lakes):
            continue
        base_h = elev[my][mx]
        lake_tiles = [(mx, my)]
        if lake_max_tiles <= 4:
            for dx, dy in _NEIGHBORS_4:
                nx, ny = mx + dx, my + dy
                if (
                    2 <= nx < width - 2
                    and 2 <= ny < height - 2
                    and landform[ny][nx] != Landform.OCEAN
                    and (nx, ny) not in locked
                    and (nx, ny) not in lake_id_by_coord
                    and abs(elev[ny][nx] - base_h) <= 0.035
                ):
                    lake_tiles.append((nx, ny))
                    if len(lake_tiles) >= lake_max_tiles:
                        break
        else:
            # BFS expansion for broader continental lakes on large maps
            q_i = 0
            in_lk = {(mx, my)}
            while q_i < len(lake_tiles) and len(lake_tiles) < lake_max_tiles:
                lx, ly = lake_tiles[q_i]
                q_i += 1
                for dx, dy in _NEIGHBORS_4:
                    nx, ny = lx + dx, ly + dy
                    if (
                        2 <= nx < width - 2
                        and 2 <= ny < height - 2
                        and (nx, ny) not in in_lk
                        and landform[ny][nx] != Landform.OCEAN
                        and (nx, ny) not in locked
                        and (nx, ny) not in lake_id_by_coord
                        and abs(elev[ny][nx] - base_h) <= 0.045
                    ):
                        in_lk.add((nx, ny))
                        lake_tiles.append((nx, ny))
                        if len(lake_tiles) >= lake_max_tiles:
                            break

        lk_id = len(lakes) + 1
        lk_name = _LAKE_NAMES[(lk_id - 1) % len(_LAKE_NAMES)]
        for tx, ty in lake_tiles:
            lake_grid[ty][tx] = True
            lake_id_by_coord[(tx, ty)] = lk_id
            landform[ty][tx] = Landform.BASIN
            elev[ty][tx] = base_h

        lakes.append(
            Lake(
                id=lk_id,
                name=lk_name,
                center=(mx, my),
                tiles=lake_tiles,
                elevation=base_h,
                is_basin_lake=True,
            )
        )

    # Guarantee at least 1 inland lake even on seeds with smooth downhill slopes
    if not lakes:
        basin_cands = [
            (x, y)
            for y in range(8, height - 8)
            for x in range(8, width - 8)
            if landform[y][x] == Landform.BASIN and (x, y) not in locked
        ]
        if not basin_cands:
            basin_cands = [
                (x, y)
                for y in range(10, height - 10)
                for x in range(10, width - 10)
                if landform[y][x] in (Landform.PLAIN, Landform.VALLEY) and (x, y) not in locked
            ]
        if basin_cands:
            basin_cands.sort(key=lambda c: (elev[c[1]][c[0]], c[1], c[0]))
            mx, my = basin_cands[0]
            base_h = elev[my][mx]
            lake_tiles = [(mx, my)]
            lake_grid[my][mx] = True
            lake_id_by_coord[(mx, my)] = 1
            landform[my][mx] = Landform.BASIN
            downstream[my][mx] = None
            lakes.append(
                Lake(id=1, name=_LAKE_NAMES[0], center=(mx, my), tiles=lake_tiles, elevation=base_h, is_basin_lake=True)
            )

    # 3. Flow Accumulation (elevation descending so water strictly moves downhill)
    land_sorted = [
        (x, y)
        for y in range(1, height - 1)
        for x in range(1, width - 1)
        if landform[y][x] != Landform.OCEAN
    ]
    land_sorted.sort(key=lambda c: (-elev[c[1]][c[0]], c[1], c[0]))

    for x, y in land_sorted:
        flow_grid[y][x] += max(0.15, rainfall[y][x])
        nxt = downstream[y][x]
        if nxt is not None and landform[nxt[1]][nxt[0]] != Landform.OCEAN:
            flow_grid[nxt[1]][nxt[0]] += flow_grid[y][x]

    # 4. Watersheds (group land tiles by terminal sink: ocean mouth or basin lake)
    sink_cache: dict[tuple[int, int], tuple[int, int]] = {}

    def _find_sink(start: tuple[int, int]) -> tuple[int, int]:
        path: list[tuple[int, int]] = []
        visited: set[tuple[int, int]] = set()
        cur = start
        while True:
            if cur in sink_cache:
                sink = sink_cache[cur]
                break
            if cur in visited:
                sink = cur
                break
            visited.add(cur)
            path.append(cur)
            nxt = downstream[cur[1]][cur[0]]
            if nxt is None or lake_grid[cur[1]][cur[0]]:
                sink = cur
                break
            if landform[nxt[1]][nxt[0]] == Landform.OCEAN:
                sink = cur  # coastal mouth tile
                break
            cur = nxt
        for pt in path:
            sink_cache[pt] = sink
        return sink

    sink_buckets: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for x, y in land_sorted:
        sk = _find_sink((x, y))
        sink_buckets.setdefault(sk, []).append((x, y))

    # Merge tiny coastal drainage pockets into largest nearby watershed or assign compact IDs
    sorted_sinks = sorted(sink_buckets.items(), key=lambda kv: (-len(kv[1]), kv[0][1], kv[0][0]))
    watersheds: list[Watershed] = []
    sink_to_ws_id: dict[tuple[int, int], int] = {}
    for idx, (sink, members) in enumerate(sorted_sinks, start=1):
        # Keep top 12 meaningful watersheds; tiny 1-3 tile coastal strips map to nearest major watershed
        if idx <= 12 or len(members) >= 18:
            ws_id = len(watersheds) + 1
            mean_e = sum(elev[my][mx] for mx, my in members) / max(1, len(members))
            ws_name = f"{_RIVER_PREFIXES[(ws_id - 1) % len(_RIVER_PREFIXES)]} Basin"
            watersheds.append(
                Watershed(
                    id=ws_id,
                    name=ws_name,
                    outlet=sink,
                    tile_count=len(members),
                    mean_elevation=round(mean_e, 3),
                )
            )
            sink_to_ws_id[sink] = ws_id
            for mx, my in members:
                watershed_grid[my][mx] = ws_id
        else:
            # Assign to nearest major watershed outlet
            nearest_ws = min(
                watersheds,
                key=lambda w: (w.outlet[0] - sink[0]) ** 2 + (w.outlet[1] - sink[1]) ** 2,
            )
            sink_to_ws_id[sink] = nearest_ws.id
            nearest_ws.tile_count += len(members)
            for mx, my in members:
                watershed_grid[my][mx] = nearest_ws.id

    ws_by_id = {w.id: w for w in watersheds}

    # 5. Extract 5-8 Major Rivers strictly following downhill D8 flow from high headwaters
    headwater_cands = [
        (x, y)
        for y in range(3, height - 3)
        for x in range(3, width - 3)
        if landform[y][x] in (Landform.MOUNTAIN, Landform.HILL, Landform.PLATEAU)
        and downstream[y][x] is not None
    ]
    headwater_cands.sort(
        key=lambda c: (-(elev[c[1]][c[0]] * 0.65 + rainfall[c[1]][c[0]] * 0.35), c[1], c[0])
    )

    rivers: list[River] = []
    used_river_tiles: set[tuple[int, int]] = set()
    used_river_names: set[str] = set()

    max_rivers = 7 if map_scale <= 1.0 else min(24, int(round(7 * map_scale)))
    river_spacing_sq = 49 if map_scale <= 1.0 else int(round(49 * map_scale * map_scale * 0.6))
    for hx, hy in headwater_cands:
        if len(rivers) >= max_rivers:
            break
        if any((hx - r.source[0]) ** 2 + (hy - r.source[1]) ** 2 < river_spacing_sq for r in rivers):
            continue

        path: list[tuple[int, int]] = [(hx, hy)]
        seen: set[tuple[int, int]] = {(hx, hy)}
        cur = (hx, hy)
        reached_water = False

        for _ in range(width + height):
            nxt = downstream[cur[1]][cur[0]]
            if nxt is None:
                reached_water = lake_grid[cur[1]][cur[0]]
                break
            if nxt in seen:
                break
            if landform[nxt[1]][nxt[0]] == Landform.OCEAN:
                reached_water = True
                break
            path.append(nxt)
            seen.add(nxt)
            cur = nxt
            if lake_grid[cur[1]][cur[0]]:
                reached_water = True
                break
            if cur in used_river_tiles:
                # Tributary confluence into an existing major river
                reached_water = True
                break

        if len(path) < 6 or not reached_water:
            continue

        rid = len(rivers) + 1
        rname = f"{rng.choice(_RIVER_PREFIXES)}{rng.choice(_RIVER_SUFFIXES)} River"
        while rname in used_river_names:
            rname = f"{rng.choice(_RIVER_PREFIXES)}{rng.choice(_RIVER_SUFFIXES)} River"
        used_river_names.add(rname)

        mouth = path[-1]
        ws_id = watershed_grid[mouth[1]][mouth[0]] or (watersheds[0].id if watersheds else 1)
        discharge = round(max(flow_grid[py][px] for px, py in path), 2)

        for px, py in path:
            used_river_tiles.add((px, py))
            if river_grid[py][px] is None:
                river_grid[py][px] = rid
            # Carve fertile river valleys on non-locked plains/hills
            if (px, py) not in locked and not lake_grid[py][px] and landform[py][px] == Landform.PLAIN:
                landform[py][px] = Landform.VALLEY

        river = River(
            id=rid,
            name=rname,
            source=path[0],
            mouth=mouth,
            points=path,
            length=len(path),
            discharge=discharge,
            watershed_id=ws_id,
            has_delta=False,
        )
        rivers.append(river)
        if ws_id in ws_by_id:
            ws_by_id[ws_id].river_ids.append(rid)

    # 6. River Deltas at low-slope coastal river mouths
    deltas: list[RiverDelta] = []
    for river in rivers:
        mx, my = river.mouth
        touches_ocean = any(
            0 <= mx + dx < width and 0 <= my + dy < height and landform[my + dy][mx + dx] == Landform.OCEAN
            for dx, dy in _NEIGHBORS_8
        )
        if not touches_ocean or lake_grid[my][mx]:
            continue
        if slope[my][mx] > 0.18 and river.discharge < 6.0:
            continue

        fan_tiles: list[tuple[int, int]] = [(mx, my)]
        for dx, dy in _NEIGHBORS_8:
            nx, ny = mx + dx, my + dy
            if (
                2 <= nx < width - 2
                and 2 <= ny < height - 2
                and landform[ny][nx] != Landform.OCEAN
                and elev[ny][nx] <= elev[my][mx] + 0.08
                and any(
                    0 <= nx + ox < width and 0 <= ny + oy < height and landform[ny + oy][nx + ox] == Landform.OCEAN
                    for ox, oy in _NEIGHBORS_4
                )
            ):
                fan_tiles.append((nx, ny))
                if len(fan_tiles) >= 4:
                    break

        did = len(deltas) + 1
        river.has_delta = True
        for tx, ty in fan_tiles:
            delta_grid[ty][tx] = True
        deltas.append(
            RiverDelta(
                id=did,
                name=f"{river.name.replace(' River', '')} Delta",
                river_id=river.id,
                mouth=river.mouth,
                tiles=fan_tiles,
                fertility_bonus=0.22,
            )
        )

    # 7. Underground Water Systems (subterranean aquifers & karst springs)
    underground_waters: list[UndergroundWaterSystem] = []
    cavern_seeds = [
        (x, y)
        for y in range(6, height - 6)
        for x in range(6, width - 6)
        if landform[y][x] != Landform.OCEAN and cav[y][x] > 0.64
    ]
    cavern_seeds.sort(key=lambda c: (-cav[c[1]][c[0]], c[1], c[0]))

    chosen_aq_starts: list[tuple[int, int]] = []
    for cx, cy in cavern_seeds:
        if len(chosen_aq_starts) >= 3:
            break
        if all((cx - ox) ** 2 + (cy - oy) ** 2 >= 144 for ox, oy in chosen_aq_starts):
            chosen_aq_starts.append((cx, cy))

    if not chosen_aq_starts:
        chosen_aq_starts = [(width // 2, height // 2)]

    for idx, (sx, sy) in enumerate(chosen_aq_starts, start=1):
        aq_tiles: list[tuple[int, int]] = []
        springs: list[tuple[int, int]] = []
        cx, cy = sx, sy
        for step_i in range(16):
            if 2 <= cx < width - 2 and 2 <= cy < height - 2 and landform[cy][cx] != Landform.OCEAN:
                if (cx, cy) not in aq_tiles:
                    aq_tiles.append((cx, cy))
                    aquifer_grid[cy][cx] = idx
                    if step_i in (0, 7, 14) or landform[cy][cx] in (Landform.VALLEY, Landform.BASIN):
                        if (cx, cy) not in springs and len(springs) < 4:
                            springs.append((cx, cy))
            # Meander along subsurface cavern/elevation gradient
            nbs = [
                (cx + dx, cy + dy)
                for dx, dy in _NEIGHBORS_4
                if 3 <= cx + dx < width - 3
                and 3 <= cy + dy < height - 3
                and landform[cy + dy][cx + dx] != Landform.OCEAN
                and (cx + dx, cy + dy) not in aq_tiles
            ]
            if not nbs:
                break
            cx, cy = max(nbs, key=lambda p: cav[p[1]][p[0]] + rng.uniform(0.0, 0.25))

        if aq_tiles:
            underground_waters.append(
                UndergroundWaterSystem(
                    id=idx,
                    name=_AQUIFER_NAMES[(idx - 1) % len(_AQUIFER_NAMES)],
                    tiles=aq_tiles,
                    spring_tiles=springs or [aq_tiles[0]],
                    depth_tier=1 + (idx % 3),
                    connected_caverns=sum(1 for tx, ty in aq_tiles if cav[ty][tx] > 0.66),
                )
            )

    grids = {
        "river": river_grid,
        "lake": lake_grid,
        "delta": delta_grid,
        "watershed": watershed_grid,
        "aquifer": aquifer_grid,
        "flow": flow_grid,
    }
    return rivers, lakes, watersheds, deltas, underground_waters, grids


def _generate_climate_completion(
    seed: int,
    width: int,
    height: int,
    elev: list[list[float]],
    landform: list[list[Landform]],
    rainfall: list[list[float]],
    volc: list[list[float]],
    hydro: dict[str, list[list[Any]]],
) -> tuple[list[list[float]], list[list[float]], list[list[float]]]:
    """Step 3.3b: Compute Temperature (deg C), Humidity [0..1], and Seasonal Variation [0..1]."""
    temperature: list[list[float]] = [[15.0] * width for _ in range(height)]
    humidity: list[list[float]] = [[0.5] * width for _ in range(height)]
    seasonal: list[list[float]] = [[0.35] * width for _ in range(height)]

    # Approximate coastal distance via 2-pass Manhattan distance transform from OCEAN
    ocean_dist: list[list[int]] = [[999] * width for _ in range(height)]
    for y in range(height):
        for x in range(width):
            if landform[y][x] == Landform.OCEAN:
                ocean_dist[y][x] = 0
            else:
                if y > 0:
                    ocean_dist[y][x] = min(ocean_dist[y][x], ocean_dist[y - 1][x] + 1)
                if x > 0:
                    ocean_dist[y][x] = min(ocean_dist[y][x], ocean_dist[y][x - 1] + 1)
    for y in range(height - 1, -1, -1):
        for x in range(width - 1, -1, -1):
            if y < height - 1:
                ocean_dist[y][x] = min(ocean_dist[y][x], ocean_dist[y + 1][x] + 1)
            if x < width - 1:
                ocean_dist[y][x] = min(ocean_dist[y][x], ocean_dist[y][x + 1] + 1)

    river_grid = hydro["river"]
    lake_grid = hydro["lake"]
    delta_grid = hydro["delta"]
    aquifer_grid = hydro["aquifer"]

    for y in range(height):
        ny = (y / max(1, height - 1)) * 2.0 - 1.0
        lat = abs(ny)  # 0 equator .. 1 poles
        for x in range(width):
            h = elev[y][x]
            od = ocean_dist[y][x]
            continentality = _clamp(od / 18.0, 0.0, 1.0)
            temp_noise = (_fbm(x * 0.08 + 23.0, y * 0.08 + 47.0, seed + 223, octaves=2) - 0.5) * 4.5

            # Latitude baseline: ~29C equator -> ~-9C poles
            base_temp = 29.0 - lat * 38.0 + temp_noise
            # Elevation lapse rate above sea level (~26C drop from sea level to 1.0 peak)
            lapse = max(0.0, h - 0.26) * 28.0 if landform[y][x] != Landform.OCEAN else 0.0
            # Volcanic geothermal warmth
            geo_warmth = 9.0 * max(0.0, volc[y][x] - 0.65)
            t_c = round(_clamp(base_temp - lapse + geo_warmth, -16.0, 36.0), 2)
            temperature[y][x] = t_c

            # Humidity: rainfall + water proximity + springs - arid heat loss
            water_near = 0.0
            if landform[y][x] == Landform.OCEAN:
                water_near = 0.45
            elif od <= 2:
                water_near = 0.22
            if river_grid[y][x] is not None or lake_grid[y][x] or delta_grid[y][x]:
                water_near += 0.20
            if aquifer_grid[y][x] is not None:
                water_near += 0.08
            hum = _clamp(rainfall[y][x] * 0.68 + water_near + (0.06 if t_c > 12.0 else -0.04), 0.08, 0.99)
            humidity[y][x] = round(hum, 3)

            # Seasonal variation: stronger at mid-to-high latitudes & deep inland; mild on coasts/equator
            seas = _clamp(0.12 + lat * 0.52 + continentality * 0.34, 0.08, 0.96)
            seasonal[y][x] = round(seas, 3)

    return temperature, humidity, seasonal


def _classify_biomes(
    width: int,
    height: int,
    elev: list[list[float]],
    landform: list[list[Landform]],
    temperature: list[list[float]],
    rainfall: list[list[float]],
    humidity: list[list[float]],
    volc: list[list[float]],
    cav: list[list[float]],
    hydro: dict[str, list[list[Any]]],
    locked: dict[tuple[int, int], CanonGeographyPin],
    anchor: _Ellipse | None = None,
) -> tuple[list[list[Biome]], list[list[str]]]:
    """Step 3.4: Biome = Elevation + Temperature + Rainfall + Humidity + Latitude (respecting canon pins)."""
    raw_biomes: list[list[Biome]] = [[Biome.OCEAN] * width for _ in range(height)]
    sub_biomes: list[list[str]] = [["Deep Ocean"] * width for _ in range(height)]

    river_grid = hydro["river"]
    lake_grid = hydro["lake"]
    delta_grid = hydro["delta"]
    aquifer_grid = hydro["aquifer"]

    for y in range(height):
        ny = (y / max(1, height - 1)) * 2.0 - 1.0
        lat = abs(ny)
        for x in range(width):
            if landform[y][x] == Landform.OCEAN:
                raw_biomes[y][x] = Biome.OCEAN
                continue

            h = elev[y][x]
            t_c = temperature[y][x]
            rain = rainfall[y][x]
            hum = humidity[y][x]
            v_score = volc[y][x]
            c_score = cav[y][x]

            if v_score > 0.74 and lat < 0.80:
                raw_biomes[y][x] = Biome.VOLCANIC
            elif t_c <= 2.5 or (lat > 0.72 and h >= 0.45):
                raw_biomes[y][x] = Biome.TUNDRA
            elif c_score > 0.68 and 0.22 <= (x / width) <= 0.78 and lat < 0.72 and not lake_grid[y][x]:
                raw_biomes[y][x] = Biome.UNDERGROUND
            elif (rain >= 0.48 and hum >= 0.48 and t_c > 3.0) or (
                rain >= 0.42 and river_grid[y][x] is not None and h < 0.68
            ):
                raw_biomes[y][x] = Biome.FOREST
            else:
                raw_biomes[y][x] = Biome.PLAINS

    # 2 passes of Cellular Automata majority smoothing (skipping locked canon tiles & UNDERGROUND!)
    for _ in range(2):
        nxt = [row[:] for row in raw_biomes]
        for y in range(1, height - 1):
            for x in range(1, width - 1):
                cur = raw_biomes[y][x]
                if cur in (Biome.OCEAN, Biome.UNDERGROUND) or (x, y) in locked:
                    continue
                counts: dict[Biome, int] = {}
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        nb = raw_biomes[y + dy][x + dx]
                        if nb != Biome.OCEAN:
                            counts[nb] = counts.get(nb, 0) + 1
                if counts:
                    best_b, best_n = max(counts.items(), key=lambda kv: kv[1])
                    if best_n >= 5:
                        nxt[y][x] = best_b
        raw_biomes = nxt

    # Carve natural COASTAL ring adjacent to OCEAN (preserving volcanic peaks, tundra, and locked canon pins)
    coastal_mask = [[False] * width for _ in range(height)]
    for y in range(1, height - 1):
        for x in range(1, width - 1):
            if (x, y) in locked:
                continue
            if raw_biomes[y][x] in (Biome.OCEAN, Biome.VOLCANIC, Biome.TUNDRA):
                continue
            if any(raw_biomes[y + dy][x + dx] == Biome.OCEAN for dx, dy in _NEIGHBORS_4):
                coastal_mask[y][x] = True

    for y in range(height):
        for x in range(width):
            if coastal_mask[y][x]:
                raw_biomes[y][x] = Biome.COASTAL

    # Ensure every habitable canonical biome has a viable cluster (never touching locked canon tiles)
    _ensure_minimum_biome_clusters(raw_biomes, width, height, locked=locked, anchor=anchor)

    # Enforce locked canon biomes last so procedural passes only fill unspecified regions!
    for (cx, cy), pin in locked.items():
        if pin.lock_biome and pin.biome and pin.biome in Biome._value2member_map_:
            raw_biomes[cy][cx] = Biome(pin.biome)

    # Assign rich ecological sub_biome strings from combined Biome + Landform + Climate + Hydrology
    for y in range(height):
        for x in range(width):
            b = raw_biomes[y][x]
            lf = landform[y][x]
            t_c = temperature[y][x]
            rain = rainfall[y][x]
            hum = humidity[y][x]

            if b == Biome.OCEAN:
                sub_biomes[y][x] = "Continental Shelf" if elev[y][x] >= 0.16 else "Deep Ocean"
            elif b == Biome.COASTAL:
                if delta_grid[y][x]:
                    sub_biomes[y][x] = "River Delta Estuary"
                elif t_c < 7.0:
                    sub_biomes[y][x] = "Boreal Fjord"
                elif t_c > 22.0 and rain >= 0.55:
                    sub_biomes[y][x] = "Tropical Littoral"
                else:
                    sub_biomes[y][x] = "Temperate Coast"
            elif b == Biome.VOLCANIC:
                if lf == Landform.MOUNTAIN:
                    sub_biomes[y][x] = "Volcanic Caldera"
                elif lf in (Landform.HILL, Landform.PLATEAU):
                    sub_biomes[y][x] = "Obsidian Highlands"
                else:
                    sub_biomes[y][x] = "Geothermal Badlands"
            elif b == Biome.TUNDRA:
                if lf == Landform.MOUNTAIN:
                    sub_biomes[y][x] = "Alpine Peaks"
                elif t_c < -3.0:
                    sub_biomes[y][x] = "Glacial Tundra"
                else:
                    sub_biomes[y][x] = "Boreal Steppe"
            elif b == Biome.UNDERGROUND:
                if aquifer_grid[y][x] is not None:
                    sub_biomes[y][x] = "Flooded Karst Caverns"
                elif elev[y][x] >= 0.55:
                    sub_biomes[y][x] = "Crystal Underdark"
                else:
                    sub_biomes[y][x] = "Deep Basalt Vaults"
            elif b == Biome.FOREST:
                if rain >= 0.72 and hum >= 0.68:
                    sub_biomes[y][x] = "Temperate Rainforest"
                elif t_c < 8.5:
                    sub_biomes[y][x] = "Boreal Taiga"
                elif river_grid[y][x] is not None or lake_grid[y][x]:
                    sub_biomes[y][x] = "Riverine Grove"
                else:
                    sub_biomes[y][x] = "Deciduous Woodland"
            else:  # PLAINS / CORRUPTED_WASTELAND
                if delta_grid[y][x]:
                    sub_biomes[y][x] = "River Delta Floodplain"
                elif lf == Landform.PLATEAU:
                    sub_biomes[y][x] = "Highland Plateau"
                elif lf == Landform.BASIN or lake_grid[y][x]:
                    sub_biomes[y][x] = "Lake Basin Meadow"
                elif lf == Landform.VALLEY or river_grid[y][x] is not None:
                    sub_biomes[y][x] = "Fertile River Valley"
                elif rain < 0.36:
                    sub_biomes[y][x] = "Arid Rain-Shadow Steppe"
                else:
                    sub_biomes[y][x] = "Rolling Grasslands"

    return raw_biomes, sub_biomes


def _compute_tile_resources(
    x: int,
    y: int,
    seed: int,
    biome: Biome,
    landform: Landform,
    elevation: float,
    rainfall: float,
    humidity: float,
    has_river: bool,
    is_lake: bool,
    is_delta: bool,
    has_aquifer: bool,
    pin: CanonGeographyPin | None,
) -> dict[str, float]:
    """Step 3.5: Geology-, hydrology-, and biome-driven placement of all 9 natural resources."""
    if biome == Biome.OCEAN:
        return {}

    n_iron = _value_noise(x * 0.16 + 3.0, y * 0.16 + 5.0, seed + 307)
    n_copp = _value_noise(x * 0.17 + 11.0, y * 0.17 + 17.0, seed + 331)
    n_gold = _value_noise(x * 0.21 + 29.0, y * 0.21 + 7.0, seed + 353)
    n_silv = _value_noise(x * 0.20 + 19.0, y * 0.20 + 31.0, seed + 379)
    n_coal = _value_noise(x * 0.15 + 7.0, y * 0.15 + 41.0, seed + 401)
    n_gems = _value_noise(x * 0.23 + 37.0, y * 0.23 + 13.0, seed + 431)
    n_magi = _value_noise(x * 0.19 + 43.0, y * 0.19 + 29.0, seed + 461)

    out: dict[str, float] = {}

    # 1. Iron: mountains, hills, plateaus, underground, volcanic
    iron_geo = (
        0.48 if landform == Landform.MOUNTAIN else
        0.38 if landform in (Landform.HILL, Landform.PLATEAU) else
        0.35 if biome in (Biome.UNDERGROUND, Biome.VOLCANIC) else 0.08
    )
    iron_val = iron_geo + n_iron * 0.42 - 0.18
    if iron_val >= 0.26:
        out["iron"] = round(_clamp(iron_val, 0.0, 1.0), 3)

    # 2. Copper: hills, volcanic, underground, plateaus
    copp_geo = (
        0.44 if biome in (Biome.VOLCANIC, Biome.UNDERGROUND) else
        0.34 if landform in (Landform.HILL, Landform.PLATEAU, Landform.MOUNTAIN) else 0.06
    )
    copp_val = copp_geo + n_copp * 0.42 - 0.20
    if copp_val >= 0.28:
        out["copper"] = round(_clamp(copp_val, 0.0, 1.0), 3)

    # 3. Gold: tectonic mountains/volcanic veins + alluvial river/delta placers
    gold_geo = (
        0.42 if (landform == Landform.MOUNTAIN or biome == Biome.VOLCANIC) else
        0.30 if (has_river or is_delta) else
        0.24 if biome == Biome.UNDERGROUND else 0.02
    )
    gold_val = gold_geo + n_gold * 0.46 - 0.30
    if gold_val >= 0.32:
        out["gold"] = round(_clamp(gold_val, 0.0, 1.0), 3)

    # 4. Silver: high mountains, tundra highlands, underground vaults
    silv_geo = (
        0.42 if (biome == Biome.UNDERGROUND or landform == Landform.MOUNTAIN) else
        0.34 if biome == Biome.TUNDRA else
        0.20 if landform == Landform.HILL else 0.02
    )
    silv_val = silv_geo + n_silv * 0.44 - 0.28
    if silv_val >= 0.30:
        out["silver"] = round(_clamp(silv_val, 0.0, 1.0), 3)

    # 5. Coal: sedimentary basins, valleys, hills, forested lowlands
    coal_geo = (
        0.44 if landform in (Landform.BASIN, Landform.HILL) else
        0.30 if landform == Landform.VALLEY else
        0.22 if biome in (Biome.FOREST, Biome.UNDERGROUND) else 0.06
    )
    coal_val = coal_geo + n_coal * 0.42 - 0.22
    if coal_val >= 0.28:
        out["coal"] = round(_clamp(coal_val, 0.0, 1.0), 3)

    # 6. Precious stones: volcanic calderas, underground, high alpine mountains
    gems_geo = (
        0.48 if biome in (Biome.VOLCANIC, Biome.UNDERGROUND) else
        0.36 if landform == Landform.MOUNTAIN else 0.0
    )
    gems_val = gems_geo + n_gems * 0.45 - 0.30
    if gems_val >= 0.32:
        out["precious_stones"] = round(_clamp(gems_val, 0.0, 1.0), 3)

    # 7. Magical minerals: volcanic/underground/high peaks + subterranean karst aquifers
    magi_geo = (
        0.42 if biome in (Biome.VOLCANIC, Biome.UNDERGROUND) else
        0.30 if landform == Landform.MOUNTAIN else
        0.22 if has_aquifer else 0.04
    )
    magi_val = magi_geo + n_magi * 0.46 - 0.28
    if magi_val >= 0.30:
        out["magical_minerals"] = round(_clamp(magi_val, 0.0, 1.0), 3)

    # 8. Timber: forests and humid river valleys
    if biome == Biome.FOREST:
        out["timber"] = round(_clamp(0.55 + humidity * 0.38 + (0.08 if has_river else 0.0), 0.35, 1.0), 3)
    elif biome in (Biome.PLAINS, Biome.COASTAL) and (has_river or is_lake) and rainfall >= 0.42:
        out["timber"] = round(_clamp(0.28 + humidity * 0.28, 0.25, 0.65), 3)

    # 9. Fertile soil: river deltas, river valleys, lakeshores, temperate plains/coastal
    if biome in (Biome.PLAINS, Biome.COASTAL, Biome.FOREST):
        fert = (
            0.35
            + (0.34 if is_delta else 0.0)
            + (0.24 if has_river else 0.0)
            + (0.18 if is_lake else 0.0)
            + (0.14 if landform in (Landform.VALLEY, Landform.PLAIN) else -0.06)
            + rainfall * 0.20
            - max(0.0, elevation - 0.55) * 0.45
        )
        if fert >= 0.32:
            out["fertile_soil"] = round(_clamp(fert, 0.0, 1.0), 3)

    # Canon geography resource guarantees
    if pin is not None and pin.ensure_resources:
        for rname, min_val in pin.ensure_resources.items():
            if rname in RESOURCE_TYPES:
                out[rname] = round(max(out.get(rname, 0.0), _clamp(min_val, 0.0, 1.0)), 3)

    return out


def scale_canon_pins(pins: list[CanonGeographyPin], width: int, height: int) -> list[CanonGeographyPin]:
    """Rescale canon pins authored on the canonical 60x60 grid to a width x height map."""
    if width == 60 and height == 60:
        return list(pins)
    sx, sy = width / 60.0, height / 60.0
    return [
        CanonGeographyPin(
            id=p.id,
            name=p.name,
            x=max(2, min(width - 3, int(round(p.x * sx)))),
            y=max(2, min(height - 3, int(round(p.y * sy)))),
            radius=max(1, int(round(p.radius * min(sx, sy)))),
            biome=p.biome,
            landform=p.landform,
            min_elevation=p.min_elevation,
            max_elevation=p.max_elevation,
            lock_biome=p.lock_biome,
            ensure_resources=dict(p.ensure_resources),
        )
        for p in pins
    ]


def _label_continents(
    biomes: list[list[Biome]],
    width: int,
    height: int,
    main_xy: tuple[int, int],
    seed: int,
) -> tuple[list[list[int]], list[Continent]]:
    """4-connected land flood fill. Continent 1 is the one holding main_xy (else the largest)."""
    grid = [[0] * width for _ in range(height)]
    comps: list[list[tuple[int, int]]] = []
    for sy in range(height):
        for sx in range(width):
            if grid[sy][sx] or biomes[sy][sx] == Biome.OCEAN:
                continue
            comp = [(sx, sy)]
            grid[sy][sx] = -1
            i = 0
            while i < len(comp):
                cx, cy = comp[i]
                i += 1
                for dx, dy in _NEIGHBORS_4:
                    nx2, ny2 = cx + dx, cy + dy
                    if 0 <= nx2 < width and 0 <= ny2 < height and grid[ny2][nx2] == 0 and biomes[ny2][nx2] != Biome.OCEAN:
                        grid[ny2][nx2] = -1
                        comp.append((nx2, ny2))
            comps.append(comp)

    main_idx = next((i for i, c in enumerate(comps) if main_xy in set(c)), None)
    order = sorted(range(len(comps)), key=lambda i: (-len(comps[i]), comps[i][0]))
    if main_idx is None and order:
        main_idx = order[0]
    ranked = ([main_idx] if main_idx is not None else []) + [i for i in order if i != main_idx]
    ranked = ranked[: len(_CONT_CHARS) - 1]  # ids must fit one base-36 character

    name_off = seed % len(_CONTINENT_NAMES)
    continents: list[Continent] = []
    for rank, ci in enumerate(ranked, start=1):
        comp = comps[ci]
        for cx, cy in comp:
            grid[cy][cx] = rank
        islet = len(comp) < 6
        if rank == 1:
            name = "The Shattered Continent"
        else:
            base = _CONTINENT_NAMES[(name_off + rank) % len(_CONTINENT_NAMES)]
            name = f"{base} Isle" if islet else base
        continents.append(
            Continent(
                id=rank,
                name=name,
                tile_count=len(comp),
                centroid_x=sum(p[0] for p in comp) / len(comp),
                centroid_y=sum(p[1] for p in comp) / len(comp),
                is_islet=islet,
            )
        )
    # Any component beyond the id budget is drowned back to ocean-labelled 0 (never happens on 48..80 maps)
    for y in range(height):
        for x in range(width):
            if grid[y][x] == -1:
                grid[y][x] = 0
    return grid, continents


def _compute_sea_lanes(
    biomes: list[list[Biome]],
    cont_grid: list[list[int]],
    continents: list[Continent],
    width: int,
    height: int,
) -> list[SeaLane]:
    """Fast flat-array Dijkstra over open ocean from each continent's coast; one lane per pair (a < b)."""
    import heapq

    n = width * height
    ocean_flat = [False] * n
    cont_flat = [0] * n
    for y in range(height):
        row_off = y * width
        b_row = biomes[y]
        c_row = cont_grid[y]
        for x in range(width):
            ocean_flat[row_off + x] = b_row[x] == Biome.OCEAN
            cont_flat[row_off + x] = c_row[x]

    map_scale = max(1.0, ((width + height) * 0.5) / 60.0)
    min_cont_tiles = 4 if map_scale <= 1.0 else max(8, int(round(4.0 * map_scale * map_scale)))
    ids = [c.id for c in continents if c.tile_count >= min_cont_tiles]
    if len(ids) < 2:
        return []

    id_set = set(ids)
    # Precompute coastal source indices per continent once
    coast_sources: dict[int, list[int]] = {cid: [] for cid in ids}
    for y in range(height):
        row_off = y * width
        for x in range(width):
            cid = cont_flat[row_off + x]
            if cid not in id_set:
                continue
            touches_ocean = False
            for dx, dy in _NEIGHBORS_8:
                nx2, ny2 = x + dx, y + dy
                if 0 <= nx2 < width and 0 <= ny2 < height and ocean_flat[ny2 * width + nx2]:
                    touches_ocean = True
                    break
            if touches_ocean:
                coast_sources[cid].append(row_off + x)

    inf = 1e18
    lanes: list[SeaLane] = []
    step_stride = max(3, int(round(3 * map_scale)))

    for idx_a, a in enumerate(ids[:-1]):
        higher_targets = set(ids[idx_a + 1 :])
        sources = coast_sources.get(a)
        if not sources:
            continue
        dist = [inf] * n
        parent = [-1] * n
        heap: list[tuple[float, int]] = []
        for s_idx in sources:
            dist[s_idx] = 0.0
            heap.append((0.0, s_idx))
        heapq.heapify(heap)

        best: dict[int, tuple[float, int, int]] = {}
        max_found = 0.0
        found_count = 0
        need_count = len(higher_targets)

        while heap:
            d, cur_idx = heapq.heappop(heap)
            if d > dist[cur_idx]:
                continue
            if found_count == need_count and d >= max_found:
                break
            x = cur_idx % width
            y = cur_idx // width
            land_here = cont_flat[cur_idx] != 0
            for dx, dy in _NEIGHBORS_8:
                nx2, ny2 = x + dx, y + dy
                if not (0 <= nx2 < width and 0 <= ny2 < height):
                    continue
                n_idx = ny2 * width + nx2
                step = 1.4142 if (dx and dy) else 1.0
                if ocean_flat[n_idx]:
                    nd = d + step
                    if nd < dist[n_idx]:
                        dist[n_idx] = nd
                        parent[n_idx] = cur_idx
                        heapq.heappush(heap, (nd, n_idx))
                elif not land_here:
                    tgt = cont_flat[n_idx]
                    if tgt in higher_targets:
                        nd = d + step
                        cur = best.get(tgt)
                        if cur is None:
                            best[tgt] = (nd, cur_idx, n_idx)
                            found_count += 1
                            if nd > max_found:
                                max_found = nd
                        elif nd < cur[0]:
                            best[tgt] = (nd, cur_idx, n_idx)
                            if found_count == need_count:
                                max_found = max(v[0] for v in best.values())

        for b, (total, last_ocean_idx, port_b_idx) in best.items():
            path_idx: list[int] = [last_ocean_idx]
            cur_p = parent[last_ocean_idx]
            while cur_p >= 0:
                path_idx.append(cur_p)
                cur_p = parent[cur_p]
            path_idx.reverse()
            port_a = (path_idx[0] % width, path_idx[0] // width)
            port_b = (port_b_idx % width, port_b_idx // width)
            mid = [(pi % width, pi // width) for pi in path_idx[1:-1]]
            wps = [port_a] + mid[::step_stride] + ([mid[-1]] if mid and (len(mid) - 1) % step_stride else []) + [port_b]
            lanes.append(SeaLane(a=a, b=b, distance=round(total, 2), port_a=port_a, port_b=port_b, waypoints=wps))

    lanes.sort(key=lambda ln: (ln.a, ln.b))
    return lanes


def generate_world_map(
    seed: int,
    width: int = 60,
    height: int = 60,
    *,
    canon_pins: list[CanonGeographyPin | dict[str, Any]] | None = None,
    profile: str = "BALANCED",
) -> WorldMap:
    """
    Generate a deterministic 60x60 fantasy continent via the Phase 3 6-stage geography pipeline:
      1. Elevation & Landforms (Mountain, Hill, Plain, Valley, Plateau, Basin, Ocean)
      2. Wind Patterns & Orographic Rainfall (Rain Shadow)
      3. D8 Downhill Hydrology (Rivers, Basin Lakes, Watersheds, River Deltas, Underground Aquifers)
      4. Temperature, Humidity & Seasonal Variation
      5. Ecological Biome + Sub-Biome Matrix (respecting locked Canon Geography Pins)
      6. Geology & Biome-driven Natural Resources (9 types) + balanced yield coupling
    """
    danger_corridor_x = round(width * 0.57, 1)
    pins = scale_canon_pins([CanonGeographyPin.from_any(p) for p in (canon_pins or [])], width, height)
    locked = _build_canon_mask(width, height, pins)
    plan = _landmass_plan(seed, width, str(profile).upper())

    # Stage 1: Elevation & Landforms (multi-continent landmass plan)
    elev, slope, landform, volc, cav = _generate_elevation_and_landforms(seed, width, height, locked, plan)

    # Stage 2: Prevailing Winds & Orographic Rainfall
    wind_dx, wind_dy, rainfall = _generate_wind_and_rainfall(seed, width, height, elev, landform)

    # Stage 3: Hydrology (Rivers, Lakes, Watersheds, Deltas, Underground Water Systems)
    rivers, lakes, watersheds, deltas, underground_waters, hydro = _generate_hydrology(
        seed, width, height, elev, slope, landform, rainfall, cav, locked
    )

    # Stage 4: Temperature, Humidity & Seasonal Variation
    temperature, humidity, seasonal = _generate_climate_completion(
        seed, width, height, elev, landform, rainfall, volc, hydro
    )

    # Stage 5: Ecological Biome & Sub-Biome Classification (protecting locked canon tiles)
    raw_biomes, sub_biomes = _classify_biomes(
        width, height, elev, landform, temperature, rainfall, humidity, volc, cav, hydro, locked, plan[0]
    )

    # Stage 5b: Continents & sea lanes
    main_cx = max(2, min(width - 3, int(round((plan[0][0] + 1.0) / 2.0 * (width - 1)))))
    main_cy = max(2, min(height - 3, int(round((plan[0][1] + 1.0) / 2.0 * (height - 1)))))
    cont_grid, continents = _label_continents(raw_biomes, width, height, (main_cx, main_cy), seed)
    sea_lanes = _compute_sea_lanes(raw_biomes, cont_grid, continents, width, height)

    river_grid = hydro["river"]
    lake_grid = hydro["lake"]
    delta_grid = hydro["delta"]
    watershed_grid = hydro["watershed"]
    aquifer_grid = hydro["aquifer"]
    flow_grid = hydro["flow"]

    # Stage 6: Natural Resources & Balanced MapTile Materialization
    tiles: list[MapTile] = []
    for y in range(height):
        for x in range(width):
            b = raw_biomes[y][x]
            lf = landform[y][x]
            prof = BIOME_PROFILES[b]
            pin = locked.get((x, y))
            rid = river_grid[y][x]
            is_lk = bool(lake_grid[y][x])
            is_dt = bool(delta_grid[y][x])
            aq_id = aquifer_grid[y][x]

            res = _compute_tile_resources(
                x=x,
                y=y,
                seed=seed,
                biome=b,
                landform=lf,
                elevation=elev[y][x],
                rainfall=rainfall[y][x],
                humidity=humidity[y][x],
                has_river=(rid is not None),
                is_lake=is_lk,
                is_delta=is_dt,
                has_aquifer=(aq_id is not None),
                pin=pin,
            )

            # Balanced gameplay yield modifiers (preserving 10,000-year simulation stability)
            if b == Biome.OCEAN:
                food_y = 0.0
                def_v = 0.0
                min_r = 0.0
                cap_v = 0
            else:
                fert = res.get("fertile_soil", 0.0)
                water_food = (0.14 if is_dt else 0.0) + (0.08 if rid is not None else 0.0) + (0.05 if is_lk else 0.0)
                food_y = round(_clamp(prof.base_food_yield + water_food + fert * 0.14 - 0.04, 0.35, 1.72), 3)

                lf_def = (
                    0.55 if lf == Landform.MOUNTAIN else
                    0.30 if lf in (Landform.HILL, Landform.PLATEAU) else
                    0.15 if rid is not None else 0.0
                )
                def_v = round(_clamp(prof.base_defense + lf_def, 0.6, 4.8), 2)

                metal_sum = (
                    res.get("iron", 0.0) * 0.35
                    + res.get("copper", 0.0) * 0.25
                    + res.get("gold", 0.0) * 0.40
                    + res.get("silver", 0.0) * 0.30
                    + res.get("coal", 0.0) * 0.25
                    + res.get("precious_stones", 0.0) * 0.45
                    + res.get("magical_minerals", 0.0) * 0.50
                )
                min_r = round(_clamp(prof.mineral_richness + metal_sum * 0.45, 0.25, 3.2), 3)

                cap_mult = _clamp(0.90 + water_food * 0.65 + fert * 0.14, 0.85, 1.20)
                cap_v = int(round(prof.carrying_capacity * cap_mult))

            in_danger = (b == Biome.VOLCANIC) or (
                b not in (Biome.OCEAN, Biome.UNDERGROUND) and x >= danger_corridor_x
            )
            tiles.append(
                MapTile(
                    x=x,
                    y=y,
                    biome=b,
                    base_food_yield=food_y,
                    base_defense=def_v,
                    mineral_richness=min_r,
                    disaster_risk=prof.disaster_risk,
                    carrying_capacity=cap_v,
                    is_danger_zone=in_danger,
                    elevation=elev[y][x],
                    slope=slope[y][x],
                    landform=lf,
                    sub_biome=sub_biomes[y][x],
                    watershed_id=watershed_grid[y][x],
                    river_id=rid,
                    is_lake=is_lk,
                    is_delta=is_dt,
                    water_flow=round(flow_grid[y][x], 2),
                    aquifer_id=aq_id,
                    has_underground_water=(aq_id is not None),
                    temperature=temperature[y][x],
                    rainfall=rainfall[y][x],
                    humidity=humidity[y][x],
                    seasonal_variation=seasonal[y][x],
                    wind_dx=wind_dx[y][x],
                    wind_dy=wind_dy[y][x],
                    resources=res,
                    canon_feature_id=pin.id if pin is not None else None,
                    continent_id=cont_grid[y][x],
                )
            )

    return WorldMap(
        width=width,
        height=height,
        seed=seed,
        tiles=tiles,
        danger_corridor_x=danger_corridor_x,
        rivers=rivers,
        lakes=lakes,
        watersheds=watersheds,
        deltas=deltas,
        underground_waters=underground_waters,
        canon_pins=pins,
        continents=continents,
        sea_lanes=sea_lanes,
    )


def _ensure_minimum_biome_clusters(
    grid: list[list[Biome]],
    width: int,
    height: int,
    *,
    locked: dict[tuple[int, int], CanonGeographyPin] | None = None,
    anchor: _Ellipse | None = None,
) -> None:
    locked_coords = locked or {}
    counts: dict[Biome, int] = {b: 0 for b in Biome}
    for row in grid:
        for b in row:
            counts[b] += 1

    fallback_spots: dict[Biome, tuple[int, int]] = {
        Biome.COASTAL: (int(width * 0.18), int(height * 0.50)),
        Biome.FOREST: (int(width * 0.34), int(height * 0.45)),
        Biome.PLAINS: (int(width * 0.44), int(height * 0.55)),
        Biome.UNDERGROUND: (int(width * 0.52), int(height * 0.42)),
        Biome.TUNDRA: (int(width * 0.42), int(height * 0.14)),
        Biome.VOLCANIC: (int(width * 0.72), int(height * 0.50)),
    }
    for biome, (cx, cy) in fallback_spots.items():
        if counts[biome] < 18:
            if anchor is not None:
                # Pull the spot inside the main continent so fallback clusters never float at sea
                gx = cx / max(1, width - 1) * 2.0 - 1.0
                gy = cy / max(1, height - 1) * 2.0 - 1.0
                r = _ellipse_radial(anchor, gx, gy)
                if r > 0.55:
                    gx = anchor[0] + (gx - anchor[0]) * 0.55 / r
                    gy = anchor[1] + (gy - anchor[1]) * 0.55 / r
                    cx = int(round((gx + 1.0) / 2.0 * (width - 1)))
                    cy = int(round((gy + 1.0) / 2.0 * (height - 1)))
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    nx, ny = max(2, min(width - 3, cx + dx)), max(2, min(height - 3, cy + dy))
                    if (nx, ny) not in locked_coords and grid[ny][nx] != Biome.OCEAN:
                        grid[ny][nx] = biome
