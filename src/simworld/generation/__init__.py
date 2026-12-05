"""Procedural Generation Framework (Phase 2): Context, Seed Manager, Base Generator, Registry, Templates & Provenance."""

from simworld.generation.adapters import (
    AncientCivilizationsGenerator,
    CulturesBootstrapGenerator,
    EcoZonesGenerator,
    GeographyMapGenerator,
    GuildsGenerator,
    MagicEcosystemGenerator,
    NobilityBootstrapGenerator,
    PantheonGenerator,
    SettlementsBootstrapGenerator,
    ShadowOrdersGenerator,
    UrbanBootstrapGenerator,
    build_default_generator_registry,
)
from simworld.generation.base import BaseGenerator, GenerationResult
from simworld.generation.context import GenerationContext
from simworld.generation.provenance import ProvenanceRecord, ProvenanceStore
from simworld.generation.registry import GeneratorRegistry
from simworld.generation.seeds import (
    DEFAULT_WORLDGEN_VERSION,
    DeterministicSeedManager,
    SeedRecord,
)
from simworld.generation.templates import (
    GenerationTemplate,
    NumericRangeRule,
    TemplateRegistry,
    WeightModifier,
    WeightedOption,
    WeightedSlot,
    build_default_template_registry,
)

__all__ = [
    "AncientCivilizationsGenerator",
    "BaseGenerator",
    "CulturesBootstrapGenerator",
    "DEFAULT_WORLDGEN_VERSION",
    "DeterministicSeedManager",
    "EcoZonesGenerator",
    "GenerationContext",
    "GenerationResult",
    "GenerationTemplate",
    "GeneratorRegistry",
    "GeographyMapGenerator",
    "GuildsGenerator",
    "MagicEcosystemGenerator",
    "NobilityBootstrapGenerator",
    "NumericRangeRule",
    "PantheonGenerator",
    "ProvenanceRecord",
    "ProvenanceStore",
    "SeedRecord",
    "SettlementsBootstrapGenerator",
    "ShadowOrdersGenerator",
    "TemplateRegistry",
    "UrbanBootstrapGenerator",
    "WeightModifier",
    "WeightedOption",
    "WeightedSlot",
    "build_default_generator_registry",
    "build_default_template_registry",
]
