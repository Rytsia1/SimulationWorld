"""Species Database, Habitat Requirements, and Food-Web Registry (Phase 4, Steps 4.1 - 4.4)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class SpeciesCategory(str, Enum):
    """High-level taxonomic / ontological category of a species."""

    FLORA = "FLORA"
    FAUNA = "FAUNA"
    MAGICAL_CREATURE = "MAGICAL_CREATURE"


class TrophicRole(str, Enum):
    """Ecological role in the food chain."""

    PRODUCER = "PRODUCER"
    HERBIVORE = "HERBIVORE"
    OMNIVORE = "OMNIVORE"
    PREDATOR = "PREDATOR"
    APEX_PREDATOR = "APEX_PREDATOR"


class FoodWebRelation(str, Enum):
    """Directed interaction edge inside an ecosystem food web."""

    PREYS_ON = "PREYS_ON"
    GRAZES_ON = "GRAZES_ON"
    COMPETES_WITH = "COMPETES_WITH"
    DEPENDS_ON_RESOURCE = "DEPENDS_ON_RESOURCE"


@dataclass(slots=True)
class HabitatRequirement:
    """Environmental suitability constraints evaluated against Phase 3 geography & climate (Step 4.2)."""

    biomes: tuple[str, ...]
    preferred_landforms: tuple[str, ...] = ()
    temp_min: float = -15.0
    temp_max: float = 35.0
    rainfall_min: float = 0.0
    rainfall_max: float = 1.0
    humidity_min: float = 0.0
    humidity_max: float = 1.0
    elevation_min: float = 0.26
    elevation_max: float = 1.0
    requires_water: bool = False
    requires_aquifer: bool = False
    min_ley_flux: float = 0.0
    required_resources: tuple[str, ...] = ()

    def evaluate_suitability(
        self,
        *,
        biome: str,
        landform: str | None = None,
        temperature: float = 15.0,
        rainfall: float = 0.5,
        humidity: float = 0.5,
        elevation: float = 0.4,
        has_water: bool = False,
        has_aquifer: bool = False,
        ley_flux: float = 0.0,
        resources: dict[str, float] | None = None,
    ) -> float:
        """Compute habitat suitability score in [0.0, 1.0] for an EcoZone or MapTile."""
        if biome not in self.biomes:
            return 0.0
        if self.requires_water and not has_water:
            return 0.0
        if self.requires_aquifer and not has_aquifer:
            return 0.0
        if self.min_ley_flux > 0.0 and ley_flux < self.min_ley_flux:
            return 0.0

        score = 1.0

        # Smooth thermal tolerance penalty outside [temp_min, temp_max]
        if temperature < self.temp_min:
            delta = self.temp_min - temperature
            score *= max(0.0, 1.0 - delta / 14.0)
        elif temperature > self.temp_max:
            delta = temperature - self.temp_max
            score *= max(0.0, 1.0 - delta / 14.0)

        # Rainfall & humidity suitability
        if rainfall < self.rainfall_min:
            score *= max(0.0, 1.0 - (self.rainfall_min - rainfall) * 2.2)
        elif rainfall > self.rainfall_max:
            score *= max(0.0, 1.0 - (rainfall - self.rainfall_max) * 2.0)

        if humidity < self.humidity_min:
            score *= max(0.0, 1.0 - (self.humidity_min - humidity) * 2.0)
        elif humidity > self.humidity_max:
            score *= max(0.0, 1.0 - (humidity - self.humidity_max) * 2.0)

        # Elevation tolerance
        if elevation < self.elevation_min:
            score *= max(0.0, 1.0 - (self.elevation_min - elevation) * 3.0)
        elif elevation > self.elevation_max:
            score *= max(0.0, 1.0 - (elevation - self.elevation_max) * 3.0)

        # Landform affinity bonus/soft penalty
        if self.preferred_landforms and landform is not None:
            if landform not in self.preferred_landforms:
                score *= 0.78

        # Resource presence check
        if self.required_resources and resources is not None:
            present = sum(1 for r in self.required_resources if resources.get(r, 0.0) >= 0.15)
            if present == 0:
                score *= 0.60

        return round(max(0.0, min(1.0, score)), 3)

    def to_dict(self) -> dict[str, Any]:
        return {
            "biomes": list(self.biomes),
            "preferred_landforms": list(self.preferred_landforms),
            "temp_min": self.temp_min,
            "temp_max": self.temp_max,
            "rainfall_min": self.rainfall_min,
            "rainfall_max": self.rainfall_max,
            "humidity_min": self.humidity_min,
            "humidity_max": self.humidity_max,
            "elevation_min": self.elevation_min,
            "elevation_max": self.elevation_max,
            "requires_water": self.requires_water,
            "requires_aquifer": self.requires_aquifer,
            "min_ley_flux": self.min_ley_flux,
            "required_resources": list(self.required_resources),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HabitatRequirement:
        return cls(
            biomes=tuple(str(b) for b in data.get("biomes", ())),
            preferred_landforms=tuple(str(lf) for lf in data.get("preferred_landforms", ())),
            temp_min=float(data.get("temp_min", -15.0)),
            temp_max=float(data.get("temp_max", 35.0)),
            rainfall_min=float(data.get("rainfall_min", 0.0)),
            rainfall_max=float(data.get("rainfall_max", 1.0)),
            humidity_min=float(data.get("humidity_min", 0.0)),
            humidity_max=float(data.get("humidity_max", 1.0)),
            elevation_min=float(data.get("elevation_min", 0.26)),
            elevation_max=float(data.get("elevation_max", 1.0)),
            requires_water=bool(data.get("requires_water", False)),
            requires_aquifer=bool(data.get("requires_aquifer", False)),
            min_ley_flux=float(data.get("min_ley_flux", 0.0)),
            required_resources=tuple(str(r) for r in data.get("required_resources", ())),
        )


@dataclass(slots=True)
class FoodWebLink:
    """Directed food-chain or ecological dependency link."""

    source_species: str
    target: str  # target species name OR natural resource name
    relation: FoodWebRelation
    strength: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_species": self.source_species,
            "target": self.target,
            "relation": self.relation.value,
            "strength": self.strength,
        }


@dataclass(slots=True)
class SpeciesSpec:
    """Canonical or procedural species definition stored in SpeciesRegistry."""

    id: str
    name: str
    category: SpeciesCategory
    trophic_role: TrophicRole
    habitat: HabitatRequirement
    canonical: bool = True
    mobile: bool = True
    base_regen: float = 2.0
    resilience: float = 0.65
    magic_affinity: float = 0.0  # -1.0 (mundane, hurt by magic contam) .. +1.0 (thrives on magic)
    grazes_on: tuple[str, ...] = ()
    preys_on: tuple[str, ...] = ()
    competes_with: tuple[str, ...] = ()
    depends_on_resources: tuple[str, ...] = ()

    def food_web_links(self) -> list[FoodWebLink]:
        links: list[FoodWebLink] = []
        for target in self.grazes_on:
            links.append(FoodWebLink(self.name, target, FoodWebRelation.GRAZES_ON, 1.0))
        for target in self.preys_on:
            links.append(FoodWebLink(self.name, target, FoodWebRelation.PREYS_ON, 1.0))
        for target in self.competes_with:
            links.append(FoodWebLink(self.name, target, FoodWebRelation.COMPETES_WITH, 0.6))
        for res in self.depends_on_resources:
            links.append(FoodWebLink(self.name, res, FoodWebRelation.DEPENDS_ON_RESOURCE, 0.8))
        return links

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category.value,
            "trophic_role": self.trophic_role.value,
            "canonical": self.canonical,
            "mobile": self.mobile,
            "base_regen": self.base_regen,
            "resilience": self.resilience,
            "magic_affinity": self.magic_affinity,
            "habitat": self.habitat.to_dict(),
            "food_web": {
                "grazes_on": list(self.grazes_on),
                "preys_on": list(self.preys_on),
                "competes_with": list(self.competes_with),
                "depends_on_resources": list(self.depends_on_resources),
            },
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SpeciesSpec:
        cat = data["category"]
        role = data["trophic_role"]
        fw = data.get("food_web", {})
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            category=cat if isinstance(cat, SpeciesCategory) else SpeciesCategory(str(cat)),
            trophic_role=role if isinstance(role, TrophicRole) else TrophicRole(str(role)),
            habitat=HabitatRequirement.from_dict(data.get("habitat", {})),
            canonical=bool(data.get("canonical", True)),
            mobile=bool(data.get("mobile", True)),
            base_regen=float(data.get("base_regen", 2.0)),
            resilience=float(data.get("resilience", 0.65)),
            magic_affinity=float(data.get("magic_affinity", 0.0)),
            grazes_on=tuple(str(x) for x in fw.get("grazes_on", ())),
            preys_on=tuple(str(x) for x in fw.get("preys_on", ())),
            competes_with=tuple(str(x) for x in fw.get("competes_with", ())),
            depends_on_resources=tuple(str(x) for x in fw.get("depends_on_resources", ())),
        )


class SpeciesRegistry:
    """Central registry for Flora, Fauna, Magical Creatures, Predators, Herbivores, and Omnivores."""

    def __init__(self) -> None:
        self._by_id: dict[str, SpeciesSpec] = {}
        self._by_name: dict[str, SpeciesSpec] = {}

    def register(self, spec: SpeciesSpec, *, allow_override: bool = False) -> SpeciesSpec:
        existing = self._by_id.get(spec.id)
        if existing is not None and existing.canonical and not allow_override:
            raise ValueError(f"Canonical species '{spec.id}' ({existing.name}) is immutable and cannot be overwritten.")
        self._by_id[spec.id] = spec
        self._by_name[spec.name] = spec
        return spec

    def get(self, species_id: str) -> SpeciesSpec | None:
        return self._by_id.get(species_id)

    def find_by_name(self, name: str) -> SpeciesSpec | None:
        return self._by_name.get(name)

    def list_species(
        self,
        *,
        category: SpeciesCategory | None = None,
        trophic_role: TrophicRole | None = None,
        biome: str | None = None,
        canonical_only: bool = False,
    ) -> list[SpeciesSpec]:
        out: list[SpeciesSpec] = []
        for sid in sorted(self._by_id.keys()):
            sp = self._by_id[sid]
            if canonical_only and not sp.canonical:
                continue
            if category is not None and sp.category != category:
                continue
            if trophic_role is not None and sp.trophic_role != trophic_role:
                continue
            if biome is not None and biome not in sp.habitat.biomes:
                continue
            out.append(sp)
        return out

    def food_web_links(
        self,
        *,
        species_name: str | None = None,
        relation: FoodWebRelation | None = None,
    ) -> list[FoodWebLink]:
        links: list[FoodWebLink] = []
        targets = [self._by_name[species_name]] if (species_name and species_name in self._by_name) else self.list_species()
        for sp in targets:
            for lk in sp.food_web_links():
                if relation is not None and lk.relation != relation:
                    continue
                links.append(lk)
        return links

    def compatible_species_for_habitat(
        self,
        *,
        biome: str,
        landform: str | None = None,
        temperature: float = 15.0,
        rainfall: float = 0.5,
        humidity: float = 0.5,
        elevation: float = 0.4,
        has_water: bool = False,
        has_aquifer: bool = False,
        ley_flux: float = 0.0,
        resources: dict[str, float] | None = None,
        min_suitability: float = 0.25,
    ) -> list[tuple[SpeciesSpec, float]]:
        """Score every registered species against an environment and return sorted compatible (SpeciesSpec, score)."""
        matches: list[tuple[SpeciesSpec, float]] = []
        for sp in self.list_species(biome=biome):
            suit = sp.habitat.evaluate_suitability(
                biome=biome,
                landform=landform,
                temperature=temperature,
                rainfall=rainfall,
                humidity=humidity,
                elevation=elevation,
                has_water=has_water,
                has_aquifer=has_aquifer,
                ley_flux=ley_flux,
                resources=resources,
            )
            if suit >= min_suitability:
                matches.append((sp, suit))
        matches.sort(key=lambda pair: (-pair[1], pair[0].id))
        return matches


def load_default_species_registry() -> SpeciesRegistry:
    """Load the default SpeciesRegistry from species_catalog.json."""
    path = Path(__file__).with_name("species_catalog.json")
    raw = json.loads(path.read_text(encoding="utf-8"))
    reg = SpeciesRegistry()
    for entry in raw.get("species", []):
        reg.register(SpeciesSpec.from_dict(entry), allow_override=True)
    return reg


SPECIES_REGISTRY: SpeciesRegistry = load_default_species_registry()
SPECIES_BY_NAME: dict[str, SpeciesSpec] = {sp.name: sp for sp in SPECIES_REGISTRY.list_species()}
