"""Shared GenerationContext giving all procedural generators relational world awareness (Step 2.1)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from simworld.canon import CanonRegistry, CanonValidator
from simworld.generation.provenance import ProvenanceStore
from simworld.generation.seeds import DeterministicSeedManager
from simworld.generation.templates import TemplateRegistry
from simworld.models import World
from simworld.races import get_race_spec


@dataclass
class GenerationContext:
    """Consistent relational context passed into every procedural generator."""

    world: World
    seed_manager: DeterministicSeedManager
    provenance: ProvenanceStore
    canon_registry: CanonRegistry
    canon_validator: CanonValidator
    templates: TemplateRegistry
    simulation_year: int = 1
    parent_entities: tuple[str, ...] = ()
    parameters: dict[str, Any] = field(default_factory=dict)
    shared_artifacts: dict[str, Any] = field(default_factory=dict)

    def with_scope(
        self,
        *,
        parent_entities: tuple[str, ...] | list[str] | None = None,
        parameters: dict[str, Any] | None = None,
        simulation_year: int | None = None,
    ) -> GenerationContext:
        """Create a lightweight scoped child context sharing the same world, registries, and stores."""
        merged_params = dict(self.parameters)
        if parameters:
            merged_params.update(parameters)
        return GenerationContext(
            world=self.world,
            seed_manager=self.seed_manager,
            provenance=self.provenance,
            canon_registry=self.canon_registry,
            canon_validator=self.canon_validator,
            templates=self.templates,
            simulation_year=self.simulation_year if simulation_year is None else simulation_year,
            parent_entities=(
                self.parent_entities
                if parent_entities is None
                else tuple(str(p) for p in parent_entities)
            ),
            parameters=merged_params,
            shared_artifacts=self.shared_artifacts,
        )

    def get_geography_at(self, x: float, y: float) -> dict[str, Any]:
        """Inspect tile biome, landform, elevation, hydrology, climate, resources, ley flux & eco-zone at (x, y)."""
        info: dict[str, Any] = {
            "x": float(x),
            "y": float(y),
            "biome": None,
            "landform": None,
            "sub_biome": None,
            "elevation": 0.0,
            "slope": 0.0,
            "fertility": 0.0,
            "mineral_richness": 0.0,
            "carrying_capacity": 0,
            "is_danger_zone": False,
            "temperature": 15.0,
            "rainfall": 0.5,
            "humidity": 0.5,
            "seasonal_variation": 0.35,
            "wind": (1.0, 0.0),
            "river_id": None,
            "watershed_id": None,
            "is_lake": False,
            "is_delta": False,
            "aquifer_id": None,
            "has_underground_water": False,
            "resources": {},
            "canon_feature_id": None,
            "ley_flux": 0.0,
            "eco_zone_id": None,
        }
        tile = None
        wm = self.world.world_map
        if wm is not None and hasattr(wm, "tile_at"):
            tile = wm.tile_at(x, y)
            info["biome"] = tile.biome.value
            info["landform"] = tile.landform.value if hasattr(tile.landform, "value") else str(tile.landform)
            info["sub_biome"] = tile.sub_biome
            info["elevation"] = tile.elevation
            info["slope"] = tile.slope
            info["fertility"] = tile.base_food_yield
            info["mineral_richness"] = tile.mineral_richness
            info["carrying_capacity"] = tile.carrying_capacity
            info["is_danger_zone"] = tile.is_danger_zone
            info["temperature"] = tile.temperature
            info["rainfall"] = tile.rainfall
            info["humidity"] = tile.humidity
            info["seasonal_variation"] = tile.seasonal_variation
            info["wind"] = (tile.wind_dx, tile.wind_dy)
            info["river_id"] = tile.river_id
            info["watershed_id"] = tile.watershed_id
            info["is_lake"] = tile.is_lake
            info["is_delta"] = tile.is_delta
            info["aquifer_id"] = tile.aquifer_id
            info["has_underground_water"] = tile.has_underground_water
            info["resources"] = dict(tile.resources)
            info["canon_feature_id"] = tile.canon_feature_id

        if self.world.ley_lines:
            from simworld.magic import compute_ley_flux

            info["ley_flux"] = compute_ley_flux(self.world, x, y)

        if self.world.eco_zones and tile is not None:
            from simworld.ecology import get_eco_zone

            ez = get_eco_zone(self.world, x, y, tile.biome)
            if ez is not None:
                info["eco_zone_id"] = ez.id

        return info

    def get_settlement_environment(
        self,
        settlement_id: int,
        *,
        neighbor_radius: float = 20.0,
    ) -> dict[str, Any]:
        """Return relational geography, neighbors, faith, and culture facts around a settlement."""
        s = self.world.settlements.get(settlement_id)
        if s is None:
            return {}
        geo = self.get_geography_at(s.x, s.y)
        neighbors: list[dict[str, Any]] = []
        for other in sorted(self.world.living_settlements(), key=lambda st: st.id):
            if other.id == s.id:
                continue
            dist = math.hypot(other.x - s.x, other.y - s.y)
            if dist <= neighbor_radius:
                neighbors.append(
                    {
                        "settlement_id": other.id,
                        "name": other.name,
                        "race": other.race,
                        "subrace_id": other.subrace_id,
                        "biome": other.biome.value,
                        "culture_id": other.culture_id,
                        "distance": round(dist, 2),
                    }
                )
        return {
            "settlement_id": s.id,
            "name": s.name,
            "race": s.race,
            "subrace_id": s.subrace_id,
            "biome": s.biome.value,
            "is_danger_zone": s.is_danger_zone,
            "population": s.population,
            "urban_tier": s.urban_tier,
            "buildings": sorted(s.buildings),
            "dominant_faith_id": s.dominant_faith_id,
            "culture_id": s.culture_id,
            "ley_flux": s.ley_flux or geo["ley_flux"],
            "geography": geo,
            "neighbors": neighbors,
        }

    def get_culture_context(self, settlement_id: int) -> dict[str, Any]:
        """Return race, biome, urban, diaspora, and neighboring culture facts for culture generation."""
        env = self.get_settlement_environment(settlement_id)
        if not env:
            return {}
        s = self.world.settlements[settlement_id]
        neighbor_cultures = sorted(
            {
                str(nb["culture_id"])
                for nb in env["neighbors"]
                if nb.get("culture_id")
            }
        )
        return {
            "settlement_id": s.id,
            "settlement_name": s.name,
            "race": s.race,
            "subrace_id": s.subrace_id,
            "biome": s.biome.value,
            "urban_tier": s.urban_tier,
            "buildings": sorted(s.buildings),
            "diaspora": dict(s.diaspora),
            "neighbor_culture_ids": neighbor_cultures,
            "canon_refs": (f"race:{s.subrace_id}", "continent:shattered_continent"),
        }

    def get_race_context(self, subrace_id: str) -> dict[str, Any]:
        """Return RaceSpec traits combined with its registered CanonEntity (if present)."""
        spec = get_race_spec(subrace_id)
        canon_ent = self.canon_registry.get_entity(f"race:{spec.id}")
        return {
            "subrace_id": spec.id,
            "race": spec.race,
            "subrace": spec.subrace,
            "lifespan_min": spec.lifespan_min,
            "lifespan_max": spec.lifespan_max,
            "preferred_biomes": spec.preferred_biomes,
            "special_traits": tuple(sorted(spec.special_traits)),
            "ideology_bias": spec.ideology_bias,
            "emergent": spec.emergent,
            "canon_entity_id": canon_ent.id if canon_ent is not None else None,
        }
