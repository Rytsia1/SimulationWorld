"""Centralized simulation and world generation configuration options."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any


class WorldSizePreset(str, Enum):
    """Preset map dimensions for new world generation (Phase 12.1)."""

    COMPACT = "COMPACT"    # 48x48
    STANDARD = "STANDARD"  # 60x60 (canon default)
    LARGE = "LARGE"        # 80x80

    @property
    def dimensions(self) -> tuple[int, int]:
        if self == WorldSizePreset.COMPACT:
            return (48, 48)
        if self == WorldSizePreset.LARGE:
            return (80, 80)
        return (60, 60)


class GeographyProfile(str, Enum):
    """Macro-geography bias presets for new world generation (Phase 12.1)."""

    BALANCED = "BALANCED"
    ARCHIPELAGO = "ARCHIPELAGO"
    HIGHLAND = "HIGHLAND"
    VERDANT = "VERDANT"
    ARID_VOLCANIC = "ARID_VOLCANIC"


@dataclass
class WorldGenerationConfig:
    """Eight-parameter user-facing configuration for generating a new world (Phase 12.1)."""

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

    @property
    def map_width(self) -> int:
        return self.world_size.dimensions[0]

    @property
    def map_height(self) -> int:
        return self.world_size.dimensions[1]

    def to_simulation_config(self) -> SimulationConfig:
        max_st = max(10, min(40, int(round(20 * self.civilization_density))))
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
        return cls(
            world_seed=int(data.get("world_seed", data.get("seed", 42))),
            world_size=WorldSizePreset(str(data.get("world_size", "STANDARD")).upper()),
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
