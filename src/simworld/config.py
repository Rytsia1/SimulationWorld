"""Centralized simulation and world generation configuration options."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any


MIN_MAP_DIM = 48
MAX_MAP_DIM = 240


def clamp_map_dim(val: int) -> int:
    return max(MIN_MAP_DIM, min(MAX_MAP_DIM, int(val)))


def recommended_max_settlements(
    map_width: int,
    map_height: int,
    civilization_density: float = 1.0,
) -> int:
    """Scale active settlement cap smoothly with map area while preserving 20 at canonical 60x60."""
    area_scale = ((max(1, map_width) * max(1, map_height)) / 3600.0) ** 0.38
    base = 20.0 * max(0.85, area_scale)
    return max(10, min(80, int(round(base * civilization_density))))


class WorldSizePreset(str, Enum):
    """Preset map dimensions for new world generation (Phase 12.1 + Large Atlas expansion)."""

    COMPACT = "COMPACT"          # 48x48
    STANDARD = "STANDARD"        # 60x60 (canon default)
    LARGE = "LARGE"              # 80x80
    HUGE = "HUGE"                # 120x120
    CONTINENTAL = "CONTINENTAL"  # 180x180
    COLOSSAL = "COLOSSAL"        # 240x240
    CUSTOM = "CUSTOM"            # Custom 48..240 x 48..240

    @property
    def dimensions(self) -> tuple[int, int]:
        if self == WorldSizePreset.COMPACT:
            return (48, 48)
        if self == WorldSizePreset.LARGE:
            return (80, 80)
        if self == WorldSizePreset.HUGE:
            return (120, 120)
        if self == WorldSizePreset.CONTINENTAL:
            return (180, 180)
        if self == WorldSizePreset.COLOSSAL:
            return (240, 240)
        return (60, 60)


class GeographyProfile(str, Enum):
    """Macro-geography bias presets for new world generation (Phase 12.1)."""

    BALANCED = "BALANCED"
    SUPERCONTINENT = "SUPERCONTINENT"
    ARCHIPELAGO = "ARCHIPELAGO"
    HIGHLAND = "HIGHLAND"
    VERDANT = "VERDANT"
    ARID_VOLCANIC = "ARID_VOLCANIC"


@dataclass
class WorldGenerationConfig:
    """User-facing configuration for generating a new world (Phase 12.1 + Custom Sizes up to 240x240)."""

    world_seed: int = 42
    world_size: WorldSizePreset = WorldSizePreset.STANDARD
    geography_profile: GeographyProfile = GeographyProfile.BALANCED
    civilization_density: float = 1.0      # 0.5..2.0
    population_density: float = 1.0        # 0.5..2.0
    magical_prevalence: float = 1.0        # 0.25..2.0
    ancient_civ_density: float = 1.0       # 0.25..1.5
    cultural_diversity: float = 1.0        # 0.5..2.0
    years: int = 10_000
    snapshot_interval: int = 10
    fiend_intensity: float = 1.0
    canon_path: str | None = None
    canon_strict: bool = False
    custom_width: int | None = None
    custom_height: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.world_size, WorldSizePreset):
            self.world_size = WorldSizePreset(str(self.world_size).upper())
        if not isinstance(self.geography_profile, GeographyProfile):
            self.geography_profile = GeographyProfile(str(self.geography_profile).upper())
        self.civilization_density = max(0.5, min(2.0, float(self.civilization_density)))
        self.population_density = max(0.5, min(2.0, float(self.population_density)))
        self.magical_prevalence = max(0.25, min(2.0, float(self.magical_prevalence)))
        self.ancient_civ_density = max(0.25, min(1.5, float(self.ancient_civ_density)))
        self.cultural_diversity = max(0.5, min(2.0, float(self.cultural_diversity)))
        if self.custom_width is not None:
            self.custom_width = clamp_map_dim(self.custom_width)
        if self.custom_height is not None:
            self.custom_height = clamp_map_dim(self.custom_height)
        if self.world_size == WorldSizePreset.CUSTOM:
            if self.custom_width is None:
                self.custom_width = 160
            if self.custom_height is None:
                self.custom_height = 160

    @property
    def map_width(self) -> int:
        if self.custom_width is not None:
            return self.custom_width
        return self.world_size.dimensions[0]

    @property
    def map_height(self) -> int:
        if self.custom_height is not None:
            return self.custom_height
        return self.world_size.dimensions[1]

    def to_simulation_config(self) -> SimulationConfig:
        max_st = recommended_max_settlements(
            self.map_width,
            self.map_height,
            self.civilization_density,
        )
        return SimulationConfig(
            seed=self.world_seed,
            years=self.years,
            snapshot_interval=self.snapshot_interval,
            max_active_settlements=max_st,
            fiend_intensity=self.fiend_intensity,
            canon_path=self.canon_path,
            canon_strict=self.canon_strict,
            map_width=self.map_width,
            map_height=self.map_height,
            geography_profile=self.geography_profile.value,
            civilization_density=self.civilization_density,
            population_density=self.population_density,
            magical_prevalence=self.magical_prevalence,
            ancient_civ_density=self.ancient_civ_density,
            cultural_diversity=self.cultural_diversity,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "world_seed": self.world_seed,
            "world_size": self.world_size.value,
            "map_width": self.map_width,
            "map_height": self.map_height,
            "custom_width": self.custom_width,
            "custom_height": self.custom_height,
            "geography_profile": self.geography_profile.value,
            "civilization_density": round(self.civilization_density, 2),
            "population_density": round(self.population_density, 2),
            "magical_prevalence": round(self.magical_prevalence, 2),
            "ancient_civ_density": round(self.ancient_civ_density, 2),
            "cultural_diversity": round(self.cultural_diversity, 2),
            "years": self.years,
            "snapshot_interval": self.snapshot_interval,
            "fiend_intensity": self.fiend_intensity,
            "canon_path": self.canon_path,
            "canon_strict": self.canon_strict,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WorldGenerationConfig:
        ws = WorldSizePreset(str(data.get("world_size", "STANDARD")).upper())
        cw = data.get("custom_width")
        ch = data.get("custom_height")
        if ws == WorldSizePreset.CUSTOM:
            if cw is None and data.get("map_width") is not None:
                cw = data.get("map_width")
            if ch is None and data.get("map_height") is not None:
                ch = data.get("map_height")
        return cls(
            world_seed=int(data.get("world_seed", data.get("seed", 42))),
            world_size=ws,
            geography_profile=GeographyProfile(str(data.get("geography_profile", "BALANCED")).upper()),
            civilization_density=float(data.get("civilization_density", 1.0)),
            population_density=float(data.get("population_density", 1.0)),
            magical_prevalence=float(data.get("magical_prevalence", 1.0)),
            ancient_civ_density=float(data.get("ancient_civ_density", 1.0)),
            cultural_diversity=float(data.get("cultural_diversity", 1.0)),
            years=int(data.get("years", 10_000)),
            snapshot_interval=int(data.get("snapshot_interval", 10)),
            fiend_intensity=float(data.get("fiend_intensity", 1.0)),
            canon_path=data.get("canon_path"),
            canon_strict=bool(data.get("canon_strict", False)),
            custom_width=int(cw) if cw is not None else None,
            custom_height=int(ch) if ch is not None else None,
        )


@dataclass
class SimulationConfig:
    """Configuration parameters for a deterministic SimulationEngine run."""

    seed: int = 42
    years: int = 10_000
    snapshot_interval: int = 10
    max_active_settlements: int = 20
    fiend_intensity: float = 1.0
    canon_path: str | None = None
    canon_strict: bool = False
    enable_canon_anchors: bool = True
    worldgen_version: str = "2.0.0"
    # Phase 12 world generation knobs (defaults match canonical 60x60 baseline)
    map_width: int = 60
    map_height: int = 60
    geography_profile: str = "BALANCED"
    civilization_density: float = 1.0
    population_density: float = 1.0
    magical_prevalence: float = 1.0
    ancient_civ_density: float = 1.0
    cultural_diversity: float = 1.0
