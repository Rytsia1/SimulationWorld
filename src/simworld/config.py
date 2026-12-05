"""Centralized simulation configuration options."""

from __future__ import annotations

from dataclasses import dataclass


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
