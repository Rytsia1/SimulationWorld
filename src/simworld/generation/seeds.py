"""Deterministic Seed Manager with domain/generator isolation and algorithm versioning (Step 2.2)."""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass, field
from typing import Any

DEFAULT_WORLDGEN_VERSION = "2.0.0"


@dataclass(slots=True)
class SeedRecord:
    """Recorded deterministic seed derivation for reproducibility and debugging."""

    domain: str
    generator_name: str
    generator_version: str
    scope_key: str
    derived_seed: int
    worldgen_version: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "domain": self.domain,
            "generator_name": self.generator_name,
            "generator_version": self.generator_version,
            "scope_key": self.scope_key,
            "derived_seed": self.derived_seed,
            "worldgen_version": self.worldgen_version,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SeedRecord:
        return cls(
            domain=str(data["domain"]),
            generator_name=str(data["generator_name"]),
            generator_version=str(data["generator_version"]),
            scope_key=str(data["scope_key"]),
            derived_seed=int(data["derived_seed"]),
            worldgen_version=str(data["worldgen_version"]),
        )


@dataclass
class DeterministicSeedManager:
    """Derives isolated, reproducible per-generator RNG streams with explicit algorithm versioning."""

    master_seed: int
    worldgen_version: str = DEFAULT_WORLDGEN_VERSION
    derived_records: dict[str, SeedRecord] = field(default_factory=dict)
    generator_versions: dict[str, str] = field(default_factory=dict)

    def derive_seed(
        self,
        domain: str,
        generator_name: str,
        generator_version: str,
        scope_key: str = "root",
    ) -> int:
        """Deterministically derive a 64-bit integer seed isolated to a generator, version, and scope."""
        material = (
            f"{self.master_seed}|{self.worldgen_version}|{domain}|"
            f"{generator_name}|{generator_version}|{scope_key}"
        )
        digest = hashlib.sha256(material.encode("utf-8")).digest()
        # 63-bit non-negative integer so derived seeds store natively in SQLite signed 64-bit INTEGER
        derived = int.from_bytes(digest[:8], byteorder="big", signed=False) & 0x7FFFFFFFFFFFFFFF
        record_key = f"{domain}:{generator_name}@{generator_version}:{scope_key}"
        self.derived_records[record_key] = SeedRecord(
            domain=domain,
            generator_name=generator_name,
            generator_version=generator_version,
            scope_key=scope_key,
            derived_seed=derived,
            worldgen_version=self.worldgen_version,
        )
        self.generator_versions[generator_name] = generator_version
        return derived

    def rng_for(
        self,
        domain: str,
        generator_name: str,
        generator_version: str,
        scope_key: str = "root",
    ) -> tuple[int, random.Random]:
        """Return (derived_seed, isolated random.Random) for a specific generator invocation."""
        derived = self.derive_seed(
            domain=domain,
            generator_name=generator_name,
            generator_version=generator_version,
            scope_key=scope_key,
        )
        return derived, random.Random(derived)

    def compute_fingerprint(self, generator_versions: dict[str, str] | None = None) -> str:
        """Compute a deterministic 16-hex-char fingerprint covering worldgen_version and generator versions."""
        versions = dict(self.generator_versions)
        if generator_versions:
            versions.update(generator_versions)
        parts = [f"worldgen={self.worldgen_version}"] + [
            f"{name}={versions[name]}" for name in sorted(versions.keys())
        ]
        return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16]

    def is_compatible_with(
        self,
        other_worldgen_version: str,
        other_fingerprint: str,
        generator_versions: dict[str, str] | None = None,
    ) -> bool:
        """Return True only if both worldgen_version and algorithm fingerprint match identically."""
        return (
            self.worldgen_version == other_worldgen_version
            and self.compute_fingerprint(generator_versions) == other_fingerprint
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "master_seed": self.master_seed,
            "worldgen_version": self.worldgen_version,
            "generator_versions": dict(sorted(self.generator_versions.items())),
            "fingerprint": self.compute_fingerprint(),
            "derived_records": {
                k: self.derived_records[k].to_dict() for k in sorted(self.derived_records.keys())
            },
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DeterministicSeedManager:
        mgr = cls(
            master_seed=int(data["master_seed"]),
            worldgen_version=str(data.get("worldgen_version", DEFAULT_WORLDGEN_VERSION)),
            generator_versions={str(k): str(v) for k, v in data.get("generator_versions", {}).items()},
        )
        for k, raw in data.get("derived_records", {}).items():
            mgr.derived_records[str(k)] = SeedRecord.from_dict(raw)
        return mgr
