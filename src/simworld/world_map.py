"""Deterministic procedural 2D Biome & Habitat Grid (60x60) using Value Noise + Cellular Automata."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from simworld.models import Biome
from simworld.races import get_race_spec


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

    @property
    def habitable(self) -> bool:
        return self.biome != Biome.OCEAN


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


class WorldMap:
    """Lightweight deterministic 60x60 2D biome & habitat grid."""

    def __init__(self, width: int, height: int, seed: int, tiles: list[MapTile], danger_corridor_x: float) -> None:
        self.width = width
        self.height = height
        self.seed = seed
        self.tiles = tiles
        self.danger_corridor_x = danger_corridor_x
        self._habitable_by_biome: dict[Biome, list[MapTile]] = {b: [] for b in Biome if b != Biome.OCEAN}
        for t in tiles:
            if t.habitable:
                self._habitable_by_biome[t.biome].append(t)

    def tile_at(self, x: float, y: float) -> MapTile:
        ix = max(0, min(self.width - 1, int(round(x))))
        iy = max(0, min(self.height - 1, int(round(y))))
        return self.tiles[iy * self.width + ix]

    def biome_distribution(self) -> dict[str, int]:
        counts: dict[str, int] = {b.value: 0 for b in Biome}
        for t in self.tiles:
            counts[t.biome.value] += 1
        return counts

    def compute_habitat_fitness(self, subrace_id: str, tile: MapTile) -> float:
        """
        Compute habitat fitness score (~0.62 to 1.48) linking race/sub-race synergy to the 2D biome tile.
        Drives food yield, population growth, and smart expansion/relocation priorities.
        """
        spec = get_race_spec(subrace_id)
        biome = tile.biome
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

        return round(fitness, 3)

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
    ) -> MapTile | None:
        """
        Smart race-aware tile selector on the 60x60 grid:
        prioritizes preferred_biomes & Habitat Fitness, supports long-range maritime COASTAL routes,
        and enforces minimum spacing between settlements.
        """
        spec = get_race_spec(subrace_id)
        candidates: list[MapTile] = []

        # Gather strided preferred biome tiles first, then fallback to other habitable biomes
        preferred_enums = [Biome(b) for b in spec.preferred_biomes if b in Biome._value2member_map_]
        for b in preferred_enums:
            blst = self._habitable_by_biome.get(b, ())
            if blst:
                step = max(1, len(blst) // 110)
                candidates.extend(blst[::step])

        # Always include a sampled slice of other habitable biomes so races aren't permanently boxed in
        all_hab = [t for b, lst in self._habitable_by_biome.items() if b not in preferred_enums for t in lst]
        if all_hab:
            step = max(1, len(all_hab) // 100)
            candidates.extend(all_hab[::step])

        if not candidates:
            return None

        # Precompute habitat fitness once per biome (instead of per tile)
        fitness_by_biome: dict[Biome, float] = {}
        for b, blst in self._habitable_by_biome.items():
            if blst:
                fitness_by_biome[b] = self.compute_habitat_fitness(subrace_id, blst[0])

        pref_set = set(spec.preferred_biomes)
        min_dist_sq = min_dist * min_dist

        # Filter by safety (for evacuation) and minimum spacing from existing living settlements
        scored: list[tuple[float, MapTile]] = []
        for t in candidates:
            if prefer_safe and (t.is_danger_zone or t.biome == Biome.VOLCANIC):
                continue
            tx = t.x
            ty = t.y
            too_close = False
            for ox, oy in occupied_coords:
                dx = tx - ox
                dy = ty - oy
                if dx * dx + dy * dy < min_dist_sq:
                    too_close = True
                    break
            if too_close:
                continue

            fitness = fitness_by_biome.get(t.biome, 1.0)
            dist = math.hypot(tx - origin_x, ty - origin_y)
            # Maritime routes allow COASTAL origins to reach distant COASTAL ports easily
            if maritime_range and t.biome == Biome.COASTAL:
                dist_factor = 1.15 / (1.0 + dist / 45.0)
            else:
                dist_factor = 1.0 / (1.0 + dist / 18.0)

            pref_bonus = 0.70 if t.biome.value in pref_set else 0.0
            ruin_bonus = 0.55 if (prefer_ruins and t.buried_techs) else 0.0
            mineral_bonus = 0.14 * t.mineral_richness
            score = fitness * 1.4 + pref_bonus + dist_factor * 0.9 + ruin_bonus + mineral_bonus + rng.uniform(0.0, 0.25)
            scored.append((score, t))

        if not scored:
            return None

        scored.sort(key=lambda pair: pair[0], reverse=True)
        top_k = scored[: min(5, len(scored))]
        return rng.choice(top_k)[1]

    def to_compact_dict(self) -> dict[str, object]:
        """Compact Year-0 export (~3.7 KB for 60x60) for SQLite metadata & Web Visualizer."""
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


def generate_world_map(seed: int, width: int = 60, height: int = 60) -> WorldMap:
    """
    Generate a deterministic 60x60 fantasy continent via Multi-Octave Value Noise,
    latitude/tectonic climate rules, and 2-pass Cellular Automata biome smoothing.
    """
    danger_corridor_x = round(width * 0.57, 1)  # Eastern volcanic/dragon ridge corridor (~x >= 34)
    raw_biomes: list[list[Biome]] = [[Biome.OCEAN for _ in range(width)] for _ in range(height)]

    for y in range(height):
        ny = (y / max(1, height - 1)) * 2.0 - 1.0  # -1 (north) .. +1 (south)
        lat = abs(ny)  # 0 equator .. 1 poles
        for x in range(width):
            nx = (x / max(1, width - 1)) * 2.0 - 1.0
            # Radial continent mask with organic noise so ocean surrounds the landmass
            radial = math.hypot(nx * 0.96, ny * 0.98)
            elev = _fbm(x * 0.085, y * 0.085, seed + 11, octaves=3)
            land_score = elev - (radial ** 2.05) * 0.58 + 0.16

            if land_score < 0.25 or x <= 1 or x >= width - 2 or y <= 1 or y >= height - 2:
                raw_biomes[y][x] = Biome.OCEAN
                continue

            moisture = _fbm(x * 0.10 + 13.0, y * 0.10 + 7.0, seed + 29, octaves=3)
            ridge_noise = _fbm(x * 0.13 + 31.0, y * 0.09 + 5.0, seed + 53, octaves=2)
            cavern_noise = _fbm(x * 0.16 + 7.0, y * 0.16 + 19.0, seed + 79, octaves=2)

            # Eastern tectonic volcanic mountain chain (around x = 36..52)
            east_ridge = math.exp(-(((x - width * 0.72) / (width * 0.16)) ** 2.0))
            volcanic_score = east_ridge * 0.65 + ridge_noise * 0.45

            if volcanic_score > 0.74 and lat < 0.80:
                raw_biomes[y][x] = Biome.VOLCANIC
            elif lat + (elev - 0.5) * 0.24 > 0.68:
                raw_biomes[y][x] = Biome.TUNDRA
            elif cavern_noise > 0.68 and 0.22 <= (x / width) <= 0.78 and lat < 0.72:
                raw_biomes[y][x] = Biome.UNDERGROUND
            elif moisture > 0.50:
                raw_biomes[y][x] = Biome.FOREST
            else:
                raw_biomes[y][x] = Biome.PLAINS

    # 2 passes of Cellular Automata majority smoothing for cohesive natural biome clusters
    for _ in range(2):
        nxt = [row[:] for row in raw_biomes]
        for y in range(1, height - 1):
            for x in range(1, width - 1):
                cur = raw_biomes[y][x]
                if cur == Biome.OCEAN:
                    continue
                counts: dict[Biome, int] = {}
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        nb = raw_biomes[y + dy][x + dx]
                        if nb != Biome.OCEAN:
                            counts[nb] = counts.get(nb, 0) + 1
                if counts:
                    best_b, best_n = max(counts.items(), key=lambda kv: kv[1])
                    if best_n >= 5 and cur != Biome.UNDERGROUND:
                        nxt[y][x] = best_b
        raw_biomes = nxt

    # Carve natural COASTAL ring on every land tile adjacent to OCEAN (preserving volcanic peaks on far east)
    coastal_mask = [[False] * width for _ in range(height)]
    for y in range(1, height - 1):
        for x in range(1, width - 1):
            if raw_biomes[y][x] in (Biome.OCEAN, Biome.VOLCANIC, Biome.TUNDRA):
                continue
            if any(
                raw_biomes[y + dy][x + dx] == Biome.OCEAN
                for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1))
            ):
                coastal_mask[y][x] = True

    for y in range(height):
        for x in range(width):
            if coastal_mask[y][x]:
                raw_biomes[y][x] = Biome.COASTAL

    # Guarantee every one of the 6 habitable biomes has at least a viable cluster even on extreme seeds
    _ensure_minimum_biome_clusters(raw_biomes, width, height)

    # Materialize MapTile grid
    tiles: list[MapTile] = []
    for y in range(height):
        for x in range(width):
            b = raw_biomes[y][x]
            prof = BIOME_PROFILES[b]
            # UNDERGROUND is shielded from surface Dragon Migration; eastern surface & VOLCANIC are danger zones
            in_danger = (b == Biome.VOLCANIC) or (
                b not in (Biome.OCEAN, Biome.UNDERGROUND) and x >= danger_corridor_x
            )
            tiles.append(
                MapTile(
                    x=x,
                    y=y,
                    biome=b,
                    base_food_yield=prof.base_food_yield,
                    base_defense=prof.base_defense,
                    mineral_richness=prof.mineral_richness,
                    disaster_risk=prof.disaster_risk,
                    carrying_capacity=prof.carrying_capacity,
                    is_danger_zone=in_danger,
                )
            )

    return WorldMap(width=width, height=height, seed=seed, tiles=tiles, danger_corridor_x=danger_corridor_x)


def _ensure_minimum_biome_clusters(grid: list[list[Biome]], width: int, height: int) -> None:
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
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    nx, ny = max(2, min(width - 3, cx + dx)), max(2, min(height - 3, cy + dy))
                    grid[ny][nx] = biome
