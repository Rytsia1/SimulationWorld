"""Base Generator Interface & GenerationResult contract (Step 2.3)."""

from __future__ import annotations

import random
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from simworld.generation.context import GenerationContext
from simworld.generation.provenance import ProvenanceRecord


@dataclass(slots=True)
class GenerationResult:
    """Structured output returned by every BaseGenerator invocation."""

    generator_name: str
    domain: str
    generator_version: str
    derived_seed: int
    outputs: Any = None
    provenance_records: list[ProvenanceRecord] = field(default_factory=list)
    template_id: str | None = None
    canon_refs: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseGenerator(ABC):
    """Abstract base class implemented by every procedural world generator."""

    name: str = ""
    domain: str = ""
    version: str = "1.0.0"
    dependencies: tuple[str, ...] = ()
    description: str = ""

    def __init__(self) -> None:
        if not self.name or not self.domain:
            raise ValueError(
                f"Generator class {type(self).__name__} must define non-empty 'name' and 'domain'."
            )

    def run(
        self,
        context: GenerationContext,
        *,
        scope_key: str = "root",
        **params: Any,
    ) -> GenerationResult:
        """Derive an isolated deterministic RNG stream and execute generate()."""
        derived_seed, rng = context.seed_manager.rng_for(
            domain=self.domain,
            generator_name=self.name,
            generator_version=self.version,
            scope_key=scope_key,
        )
        return self.generate(context, rng, derived_seed=derived_seed, **params)

    def record_provenance(
        self,
        context: GenerationContext,
        *,
        entity_type: str,
        entity_id: int | str,
        derived_seed: int,
        template_id: str | None = None,
        canon_refs: tuple[str, ...] | list[str] = (),
        parent_entities: tuple[str, ...] | list[str] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ProvenanceRecord:
        """Helper for subclasses to record standardized provenance entries into context.provenance."""
        parents = context.parent_entities if parent_entities is None else tuple(str(p) for p in parent_entities)
        return context.provenance.record(
            entity_type=entity_type,
            entity_id=entity_id,
            seed=derived_seed,
            master_seed=context.seed_manager.master_seed,
            generator_name=self.name,
            generator_version=self.version,
            worldgen_version=context.seed_manager.worldgen_version,
            template_id=template_id,
            canon_refs=canon_refs,
            parent_entities=parents,
            simulation_year=context.simulation_year,
            metadata=metadata,
        )

    @abstractmethod
    def generate(
        self,
        context: GenerationContext,
        rng: random.Random,
        *,
        derived_seed: int,
        **params: Any,
    ) -> GenerationResult:
        """Produce domain artifacts deterministically using the isolated rng & shared context."""
