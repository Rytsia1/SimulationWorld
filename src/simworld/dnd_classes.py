"""Data-driven 12 D&D Classes (Fighter, Wizard, Cleric, Rogue, Ranger, Paladin, Bard, Druid, Warlock, Barbarian, Sorcerer, Monk)."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path

from simworld.races import get_race_spec


@dataclass(frozen=True, slots=True)
class DnDClassSpec:
    id: str
    role: str  # Frontline, Scout, Arcane, Divine, Support
    is_arcane: bool
    trait_weights: dict[str, float]
    race_affinities: tuple[str, ...]
    military_bonus: float
    research_bonus: float
    diplomacy_bonus: float
    food_bonus: float
    faith_bonus: float
    espionage_bonus: float
    quest_tags: tuple[str, ...]


def _load_dnd_classes() -> dict[str, DnDClassSpec]:
    path = Path(__file__).with_name("classes.json")
    raw = json.loads(path.read_text(encoding="utf-8"))
    catalog: dict[str, DnDClassSpec] = {}
    for entry in raw["classes"]:
        spec = DnDClassSpec(
            id=entry["id"],
            role=entry["role"],
            is_arcane=bool(entry.get("is_arcane", False)),
            trait_weights={k: float(v) for k, v in entry.get("trait_weights", {}).items()},
            race_affinities=tuple(entry.get("race_affinities", [])),
            military_bonus=float(entry.get("military_bonus", 0.0)),
            research_bonus=float(entry.get("research_bonus", 0.0)),
            diplomacy_bonus=float(entry.get("diplomacy_bonus", 0.0)),
            food_bonus=float(entry.get("food_bonus", 0.0)),
            faith_bonus=float(entry.get("faith_bonus", 0.0)),
            espionage_bonus=float(entry.get("espionage_bonus", 0.0)),
            quest_tags=tuple(entry.get("quest_tags", [])),
        )
        catalog[spec.id] = spec
    return catalog


DND_CLASS_CATALOG: dict[str, DnDClassSpec] = _load_dnd_classes()
DND_CLASS_NAMES: tuple[str, ...] = tuple(DND_CLASS_CATALOG.keys())


def get_class_spec(class_id: str) -> DnDClassSpec:
    return DND_CLASS_CATALOG.get(class_id, DND_CLASS_CATALOG["Fighter"])


def assign_dnd_class(
    traits: dict[str, float],
    subrace_id: str,
    rng: random.Random,
    preferred_role: str | None = None,
) -> str:
    """Deterministically assign one of the 12 D&D classes weighted by character traits and race."""
    rspec = get_race_spec(subrace_id)
    race_name = rspec.race

    weights: list[float] = []
    names: list[str] = []
    for cname, cspec in DND_CLASS_CATALOG.items():
        score = 0.45
        for tname, tw in cspec.trait_weights.items():
            score += (traits.get(tname, 0.5) - 0.35) * tw
        if race_name in cspec.race_affinities:
            score += 0.35
        if subrace_id == "dark_elf" and cname in ("Rogue", "Warlock", "Wizard"):
            score += 0.35
        elif subrace_id == "wood_elf" and cname in ("Ranger", "Druid", "Monk"):
            score += 0.35
        elif subrace_id == "high_elf" and cname in ("Wizard", "Bard", "Cleric"):
            score += 0.35
        elif subrace_id == "tiefling" and cname in ("Warlock", "Sorcerer", "Rogue", "Bard"):
            score += 0.30
        elif subrace_id == "aasimar" and cname in ("Paladin", "Cleric", "Sorcerer"):
            score += 0.45
        if preferred_role is not None:
            score += 1.2 if cspec.role == preferred_role else -0.35
        names.append(cname)
        weights.append(max(0.05, score))

    total = sum(weights)
    pick = rng.random() * total
    acc = 0.0
    for cname, w in zip(names, weights):
        acc += w
        if pick <= acc:
            return cname
    return names[-1]
