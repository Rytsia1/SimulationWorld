"""Provenance Tracking for every procedurally generated world entity (Step 2.6)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass(slots=True)
class ProvenanceRecord:
    """Reproducibility and lineage record for a single procedurally generated entity."""

    entity_type: str
    entity_id: str
    seed: int
    master_seed: int
    generator_name: str
    generator_version: str
    worldgen_version: str
    template_id: str | None = None
    canon_refs: tuple[str, ...] = ()
    parent_entities: tuple[str, ...] = ()
    simulation_year: int = 0
    sequence: int = 0
    created_at_utc: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def record_key(self) -> str:
        return f"{self.entity_type}:{self.entity_id}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_key": self.record_key,
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "seed": self.seed,
            "master_seed": self.master_seed,
            "generator_name": self.generator_name,
            "generator_version": self.generator_version,
            "worldgen_version": self.worldgen_version,
            "template_id": self.template_id,
            "canon_refs": list(self.canon_refs),
            "parent_entities": list(self.parent_entities),
            "simulation_year": self.simulation_year,
            "sequence": self.sequence,
            "created_at_utc": self.created_at_utc,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProvenanceRecord:
        return cls(
            entity_type=str(data["entity_type"]),
            entity_id=str(data["entity_id"]),
            seed=int(data["seed"]),
            master_seed=int(data["master_seed"]),
            generator_name=str(data["generator_name"]),
            generator_version=str(data["generator_version"]),
            worldgen_version=str(data["worldgen_version"]),
            template_id=str(data["template_id"]) if data.get("template_id") is not None else None,
            canon_refs=tuple(str(r) for r in data.get("canon_refs", ())),
            parent_entities=tuple(str(p) for p in data.get("parent_entities", ())),
            simulation_year=int(data.get("simulation_year", 0)),
            sequence=int(data.get("sequence", 0)),
            created_at_utc=str(data["created_at_utc"]) if data.get("created_at_utc") is not None else None,
            metadata=dict(data.get("metadata", {})),
        )


@dataclass
class ProvenanceStore:
    """Central O(1) lookup store for all entity provenance records on a World."""

    records: dict[str, ProvenanceRecord] = field(default_factory=dict)
    next_sequence: int = 1
    record_wall_clock: bool = False

    def record(
        self,
        *,
        entity_type: str,
        entity_id: int | str,
        seed: int,
        master_seed: int,
        generator_name: str,
        generator_version: str,
        worldgen_version: str,
        template_id: str | None = None,
        canon_refs: tuple[str, ...] | list[str] = (),
        parent_entities: tuple[str, ...] | list[str] = (),
        simulation_year: int = 0,
        metadata: dict[str, Any] | None = None,
    ) -> ProvenanceRecord:
        """Create and store a ProvenanceRecord indexed by '<entity_type>:<entity_id>'."""
        seq = self.next_sequence
        self.next_sequence += 1
        ts = datetime.now(timezone.utc).isoformat() if self.record_wall_clock else None
        rec = ProvenanceRecord(
            entity_type=str(entity_type),
            entity_id=str(entity_id),
            seed=int(seed),
            master_seed=int(master_seed),
            generator_name=str(generator_name),
            generator_version=str(generator_version),
            worldgen_version=str(worldgen_version),
            template_id=str(template_id) if template_id is not None else None,
            canon_refs=tuple(str(c) for c in canon_refs),
            parent_entities=tuple(str(p) for p in parent_entities),
            simulation_year=int(simulation_year),
            sequence=seq,
            created_at_utc=ts,
            metadata=dict(metadata or {}),
        )
        self.records[rec.record_key] = rec
        return rec

    def get(self, entity_type: str, entity_id: int | str) -> ProvenanceRecord | None:
        return self.records.get(f"{entity_type}:{entity_id}")

    def list_by_type(self, entity_type: str) -> list[ProvenanceRecord]:
        return sorted(
            (r for r in self.records.values() if r.entity_type == entity_type),
            key=lambda r: (r.sequence, r.record_key),
        )

    def list_by_generator(self, generator_name: str) -> list[ProvenanceRecord]:
        return sorted(
            (r for r in self.records.values() if r.generator_name == generator_name),
            key=lambda r: (r.sequence, r.record_key),
        )

    def list_children(self, parent_key: str) -> list[ProvenanceRecord]:
        """Return all provenance records that list parent_key in parent_entities."""
        return sorted(
            (r for r in self.records.values() if parent_key in r.parent_entities),
            key=lambda r: (r.sequence, r.record_key),
        )

    def all_records(self) -> list[ProvenanceRecord]:
        return sorted(self.records.values(), key=lambda r: (r.sequence, r.record_key))

    def to_dict(self) -> dict[str, Any]:
        return {
            "next_sequence": self.next_sequence,
            "record_wall_clock": self.record_wall_clock,
            "records": [r.to_dict() for r in self.all_records()],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProvenanceStore:
        store = cls(
            next_sequence=int(data.get("next_sequence", 1)),
            record_wall_clock=bool(data.get("record_wall_clock", False)),
        )
        for raw in data.get("records", []):
            rec = ProvenanceRecord.from_dict(raw)
            store.records[rec.record_key] = rec
        return store
