"""Core data models for the headless history simulator."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Biome(str, Enum):
    SAFE_COAST = "Safe Coast"
    ANCIENT_FOREST = "Ancient Forest"
    MYSTIC_HIGHLANDS = "Mystic Highlands"
    SUNKEN_RUINS = "Sunken Ruins"
    DRAGON_PEAKS = "Dragon Peaks"


TRAIT_NAMES: tuple[str, ...] = (
    "courage",
    "cunning",
    "ambition",
    "caution",
    "empathy",
    "curiosity",
)


@dataclass(slots=True)
class Region:
    """A discoverable geographic site on the 100x100 fantasy continent."""

    id: int
    name: str
    biome: Biome
    x: float
    y: float
    is_danger_zone: bool
    fertility: float  # Food multiplier (e.g., 0.65 to 1.45)
    relic_richness: float  # Arcane/tech discovery multiplier (0.5 to 2.2)
    carrying_capacity: int  # Base sustainable population before tech scaling
    discovered: bool = False
    settled_by: int | None = None


@dataclass(slots=True)
class GlobalThreat:
    """Periodic continent-wide threat tracked on World."""

    name: str
    interval_years: int
    next_trigger_year: int
    severity: float
    description: str


@dataclass(slots=True)
class Character:
    """Tracked notable individual (founder, ruler, heir, explorer)."""

    id: int
    name: str
    house: str
    age: int
    parent_id: int | None
    alive: bool
    traits: dict[str, float]
    birth_year: int
    settlement_id: int | None = None
    role: str = "RULER"
    death_year: int | None = None
    death_cause: str | None = None
    is_dragon_tamer: bool = False
    children_count: int = 0

    def trait(self, key: str) -> float:
        return self.traits.get(key, 0.5)


@dataclass(slots=True)
class Settlement:
    """Aggregate population hub governed by a notable Character."""

    id: int
    name: str
    population: int
    food: float
    x: float
    y: float
    tech_level: float
    ruler_id: int | None
    is_danger_zone: bool
    biome: Biome
    region_id: int
    founded_year: int
    alive: bool = True
    destroyed_year: int | None = None
    fortification: float = 0.0  # 0.0 to 1.0 fireproofing/walls
    relics: int = 0
    allies: set[int] = field(default_factory=set)
    rivals: set[int] = field(default_factory=set)
    last_action: str = "FOUNDED"


@dataclass(slots=True)
class EventLog:
    """Structured historical event emitted by the simulation."""

    year: int
    event_type: str
    impact_score: int  # 1 to 10
    actor_ids: list[int]
    settlement_id: int | None
    summary: str


@dataclass(slots=True)
class YearlySnapshot:
    """Periodic world-state telemetry for fast charting and analytics."""

    year: int
    total_population: int
    active_settlements: int
    avg_tech_level: float
    dragonbond_houses: int
    total_food: float
    dragon_population: int = 35
    migration_year: bool = False


@dataclass(slots=True)
class SettlementSnapshot:
    """Per-settlement snapshot captured at each telemetry interval for 2D map animation."""

    year: int
    settlement_id: int
    name: str
    x: float
    y: float
    population: int
    house: str
    ruler_name: str
    tech_level: float
    biome: str
    is_danger_zone: bool
    dragon_shielded: bool
    status: str  # "active" or "destroyed"


@dataclass
class World:
    """Root simulation state container."""

    year: int
    seed: int
    settlements: dict[int, Settlement] = field(default_factory=dict)
    characters: dict[int, Character] = field(default_factory=dict)
    global_threats: list[GlobalThreat] = field(default_factory=list)
    regions: dict[int, Region] = field(default_factory=dict)
    dragonbond_houses: set[str] = field(default_factory=set)
    house_founding_years: dict[str, int] = field(default_factory=dict)
    house_extinction_years: dict[str, int] = field(default_factory=dict)
    ever_bonded_houses: set[str] = field(default_factory=set)
    danger_corridor_x: float = 52.0  # Eastern threshold of Dragon Migration Corridor
    dragon_population: int = 35  # Aggregate wild wyrm brood count on the continent
    extinct: bool = False
    extinction_year: int | None = None
    next_settlement_id: int = 1
    next_character_id: int = 1
    next_region_id: int = 1

    def living_settlements(self) -> list[Settlement]:
        return [s for s in self.settlements.values() if s.alive]

    def total_population(self) -> int:
        return sum(s.population for s in self.settlements.values() if s.alive)

    def settlement_is_dragon_shielded(self, settlement: Settlement) -> bool:
        if settlement.ruler_id is None:
            return False
        ruler = self.characters.get(settlement.ruler_id)
        return bool(ruler and ruler.alive and ruler.house in self.dragonbond_houses)

    def allocate_settlement_id(self) -> int:
        sid = self.next_settlement_id
        self.next_settlement_id += 1
        return sid

    def allocate_character_id(self) -> int:
        cid = self.next_character_id
        self.next_character_id += 1
        return cid

    def allocate_region_id(self) -> int:
        rid = self.next_region_id
        self.next_region_id += 1
        return rid
