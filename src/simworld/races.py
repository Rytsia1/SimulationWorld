"""Data-driven Race & Sub-race registry and Emergent Hybrid Race (Half-Elf & Half-Orc) mechanics."""

from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from simworld.models import (
    Character,
    DiplomacyStatus,
    Region,
    Settlement,
    TRAIT_NAMES,
    World,
)

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]


@dataclass(frozen=True, slots=True)
class RaceSpec:
    id: str
    race: str
    subrace: str
    lifespan_min: int
    lifespan_max: int
    pop_growth_modifier: float
    trait_biases: dict[str, float]
    preferred_biomes: tuple[str, ...]
    disaster_resistances: dict[str, float]
    special_traits: frozenset[str]
    ideology_bias: str
    emergent: bool = False
    element: str | None = None
    alignment_group: str | None = None

    def has_trait(self, name: str) -> bool:
        return name in self.special_traits

    def resistance(self, disaster: str) -> float:
        return self.disaster_resistances.get(disaster, 0.0)


def _load_races() -> dict[str, RaceSpec]:
    data_path = Path(__file__).with_name("races.json")
    raw = json.loads(data_path.read_text(encoding="utf-8"))
    catalog: dict[str, RaceSpec] = {}
    for entry in raw["races"]:
        spec = RaceSpec(
            id=entry["id"],
            race=entry["race"],
            subrace=entry["subrace"],
            lifespan_min=int(entry["lifespan_min"]),
            lifespan_max=int(entry["lifespan_max"]),
            pop_growth_modifier=float(entry["pop_growth_modifier"]),
            trait_biases={k: float(v) for k, v in entry.get("trait_biases", {}).items()},
            preferred_biomes=tuple(entry.get("preferred_biomes", [])),
            disaster_resistances={k: float(v) for k, v in entry.get("disaster_resistances", {}).items()},
            special_traits=frozenset(entry.get("special_traits", [])),
            ideology_bias=str(entry.get("ideology_bias", "Traditionalist")),
            emergent=bool(entry.get("emergent", False)),
            element=entry.get("element"),
            alignment_group=entry.get("alignment_group"),
        )
        catalog[spec.id] = spec
    return catalog


RACE_CATALOG: dict[str, RaceSpec] = _load_races()

CHROMATIC_DRAGONBORN_IDS: tuple[str, ...] = tuple(
    rid for rid, r in RACE_CATALOG.items() if r.alignment_group == "Chromatic"
)
METALLIC_DRAGONBORN_IDS: tuple[str, ...] = tuple(
    rid for rid, r in RACE_CATALOG.items() if r.alignment_group == "Metallic"
)


def get_race_spec(subrace_id: str) -> RaceSpec:
    return RACE_CATALOG.get(subrace_id, RACE_CATALOG["human"])


def apply_race_trait_biases(base_traits: dict[str, float], subrace_id: str) -> dict[str, float]:
    """Apply a race/sub-race's trait_biases clamped safely into [0.05, 0.98]."""
    spec = get_race_spec(subrace_id)
    out: dict[str, float] = {}
    for t in TRAIT_NAMES:
        val = base_traits.get(t, 0.5) + spec.trait_biases.get(t, 0.0)
        out[t] = round(max(0.05, min(0.98, val)), 3)
    return out


def compute_annual_mortality(age: int, subrace_id: str, tech_level: float, extra_lifespan: int = 0) -> float:
    """
    Compute race-aware annual death probability using lifespan_min & lifespan_max.
    Elves (600-750y) can reign for centuries whilfe Humans (70-85y) & Hal-Orcs (65-75y) turn over every few decades.
    Divine Chosen receive +50 years via extra_lifespan.
    """
    spec = get_race_spec(subrace_id)
    # Tech modestly extends lifespan (up to ~12% of lifespan_min)
    longevity_bonus = min(spec.lifespan_min * 0.12, tech_level * (spec.lifespan_min * 0.014))
    l_min = spec.lifespan_min + longevity_bonus + extra_lifespan
    l_max = spec.lifespan_max + longevity_bonus + extra_lifespan

    # Youth & prime years: very low accidental/illness baseline, scaled slightly inversely with lifespan
    prime_end = l_min * 0.65
    if age < prime_end:
        base_youth = 0.0028 if spec.lifespan_min <= 120 else (0.0011 if spec.lifespan_min <= 350 else 0.00055)
        if spec.has_trait("plague_resistance"):
            base_youth *= 0.65
        return base_youth

    # Aging transition toward lifespan_min
    if age < l_min:
        frac = (age - prime_end) / max(1.0, l_min - prime_end)
        return 0.004 + 0.032 * (frac ** 2.0)

    # Elder years between lifespan_min and lifespan_max -> steep rise
    span = max(8.0, l_max - l_min)
    over = (age - l_min) / span
    return min(0.92, 0.055 + 0.36 * (over ** 1.65))


def step_emergent_races_decadal(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    create_faction_fn: Callable[[World, Settlement, Character, random.Random], object],
    spawn_char_fn: Callable[[World, str, str, int, int | None, int, str, random.Random], Character],
    recompute_stats_fn: Callable[[Settlement], None],
    get_rel_fn: Callable[[World, int, int], object],
    max_active_settlements: int = 20,
) -> None:
    """
    Checked once every 10 years for speed:
      1. Half-Elf: emerges when Human & Elf settlements are ALLIED or peaceful neighbors for >= 50 consecutive years.
         Can later found neutral Half-Elf trade cities.
      2. Half-Orc: emerges on war-torn border settlements with high conflict_heat / harsh military assimilation.
         Can later break away or claim ruined frontier sites to found aggressive Half-Orc warbands.
    """
    living = world.living_settlements()
    if len(living) < 2:
        return

    # --- 1. Track Human <-> Elf consecutive peaceful/allied decades ---
    humans = [s for s in living if s.race == "Human"]
    elves = [s for s in living if s.race == "Elf"]
    active_pairs: set[tuple[int, int]] = set()

    for h in humans:
        for e in elves:
            pair = (h.id, e.id)
            active_pairs.add(pair)
            rel = get_rel_fn(world, h.faction_id, e.faction_id)
            dist = math.hypot(h.x - e.x, h.y - e.y)
            peace_radius = world.map_width * 0.48
            peaceful_neighbors = (
                rel.status == DiplomacyStatus.ALLIED
                or (rel.status != DiplomacyStatus.AT_WAR and rel.score >= 8.0 and dist <= peace_radius)
            )
            if peaceful_neighbors:
                prev = world.human_elf_peace_years.get(pair, 0)
                nxt = prev + 10
                world.human_elf_peace_years[pair] = nxt

                if nxt >= 50 and h.minority_race is None and e.minority_race is None:
                    if world.canon_registry is not None:
                        from simworld.canon import CanonRegistry, CanonValidator

                        if isinstance(world.canon_registry, CanonRegistry):
                            if not CanonValidator(world.canon_registry).validate_race(
                                "half_elf", "Half-Elf", is_emergent=True
                            ).valid:
                                continue
                    host = h if rng.random() < 0.65 else e
                    host.minority_race = "half_elf"
                    first_ever = "half_elf" not in world.emerged_races
                    world.emerged_races.add("half_elf")
                    world.human_elf_peace_years[pair] = 0
                    emit(
                        "EMERGENT_RACE_BORN",
                        9,
                        (
                            f"EMERGENT PEOPLE: After {nxt} consecutive years of peace between {h.name} (Human) "
                            f"and {e.name} ({get_race_spec(e.subrace_id).subrace}), a distinct Half-Elf community "
                            f"emerged in {host.name}"
                            + (" — the first Half-Elves in the continent's history!" if first_ever else ".")
                        ),
                        [cid for cid in (h.ruler_id, e.ruler_id) if cid is not None],
                        host.id,
                    )
            else:
                world.human_elf_peace_years[pair] = 0

    # Clean stale pairs
    for pair in list(world.human_elf_peace_years.keys()):
        if pair not in active_pairs:
            del world.human_elf_peace_years[pair]

    # Peaceful Half-Elf neutral trade city founding (prioritizes safe COASTAL / PLAINS / FOREST tiles on 60x60 grid)
    if len(living) < max_active_settlements:
        he_hosts = [s for s in living if s.minority_race == "half_elf" and s.population >= 180]
        if he_hosts and rng.random() < 0.36:
            host = rng.choice(he_hosts)
            dest = _pick_hybrid_region(world, host, "half_elf", prefer_safe=True, prefer_ruins=False, rng=rng)
            if dest is not None:
                _found_hybrid_settlement(
                    world=world,
                    origin=host,
                    dest=dest,
                    subrace_id="half_elf",
                    rng=rng,
                    emit=emit,
                    create_faction_fn=create_faction_fn,
                    spawn_char_fn=spawn_char_fn,
                    recompute_stats_fn=recompute_stats_fn,
                    get_rel_fn=get_rel_fn,
                    friendly_rel=32.0,
                    flavor="peacefully split off to establish a neutral Half-Elf trade haven",
                )
                host.minority_race = None

    # --- 2. Half-Orc emergence from prolonged frontier war / harsh assimilation ---
    for s in living:
        if s.race == "Half-Orc" or s.minority_race is not None:
            continue
        is_frontier_military = s.race in ("Human", "Dragonborn") or s.is_danger_zone
        if is_frontier_military and s.conflict_heat >= 4 and world.year >= 80:
            if world.canon_registry is not None:
                from simworld.canon import CanonRegistry, CanonValidator

                if isinstance(world.canon_registry, CanonRegistry):
                    if not CanonValidator(world.canon_registry).validate_race(
                        "half_orc", "Half-Orc", is_emergent=True
                    ).valid:
                        continue
            if rng.random() < 0.42:
                s.minority_race = "half_orc"
                s.conflict_heat = 0
                first_ever = "half_orc" not in world.emerged_races
                world.emerged_races.add("half_orc")
                emit(
                    "EMERGENT_RACE_BORN",
                    9,
                    (
                        f"EMERGENT PEOPLE: Decades of brutal border warfare and harsh military assimilation around "
                        f"{s.name} forged a resilient Half-Orc population"
                        + (" — the first Half-Orcs in recorded history!" if first_ever else ".")
                    ),
                    [s.ruler_id] if s.ruler_id else [],
                    s.id,
                )

    # Half-Orc independent warband founding (eagerly claims ruined / harsh VOLCANIC or TUNDRA frontier tiles!)
    living = world.living_settlements()
    if len(living) < max_active_settlements:
        ho_hosts = [s for s in living if s.minority_race == "half_orc" and s.population >= 120]
        if ho_hosts and rng.random() < 0.45:
            host = rng.choice(ho_hosts)
            dest = _pick_hybrid_region(world, host, "half_orc", prefer_safe=False, prefer_ruins=True, rng=rng)
            if dest is not None:
                _found_hybrid_settlement(
                    world=world,
                    origin=host,
                    dest=dest,
                    subrace_id="half_orc",
                    rng=rng,
                    emit=emit,
                    create_faction_fn=create_faction_fn,
                    spawn_char_fn=spawn_char_fn,
                    recompute_stats_fn=recompute_stats_fn,
                    get_rel_fn=get_rel_fn,
                    friendly_rel=-35.0,
                    flavor="broke away from the war-torn borderlands to rebuild an aggressive Half-Orc stronghold",
                )
                host.minority_race = None
                host.conflict_heat = max(0, host.conflict_heat - 3)


def _pick_hybrid_region(
    world: World,
    host: Settlement,
    subrace_id: str,
    prefer_safe: bool,
    prefer_ruins: bool,
    rng: random.Random,
) -> Region | None:
    if world.world_map is not None:
        from simworld.worldgen import create_region_for_tile

        occupied = [(s.x, s.y) for s in world.living_settlements()]
        tile = world.world_map.find_best_expansion_tile(
            origin_x=host.x,
            origin_y=host.y,
            subrace_id=subrace_id,
            occupied_coords=occupied,
            rng=rng,
            min_dist=5.5,
            prefer_safe=prefer_safe,
            maritime_range=(host.biome.value == "COASTAL"),
            prefer_ruins=prefer_ruins,
        )
        if tile is None:
            return None
        used = {r.name for r in world.regions.values()}
        return create_region_for_tile(world, tile, rng, used)

    unsettled = [
        r for r in world.regions.values()
        if r.settled_by is None and (not prefer_safe or not r.is_danger_zone)
    ]
    if not unsettled:
        return None
    return min(unsettled, key=lambda r: math.hypot(r.x - host.x, r.y - host.y))


def _found_hybrid_settlement(
    world: World,
    origin: Settlement,
    dest: Region,
    subrace_id: str,
    rng: random.Random,
    emit: EmitFn,
    create_faction_fn: Callable[[World, Settlement, Character, random.Random], object],
    spawn_char_fn: Callable[[World, str, str, int, int | None, int, str, random.Random], Character],
    recompute_stats_fn: Callable[[Settlement], None],
    get_rel_fn: Callable[[World, int, int], object],
    friendly_rel: float,
    flavor: str,
) -> None:
    spec = get_race_spec(subrace_id)
    settlers = max(65, min(145, int(origin.population * 0.24)))
    origin.population = max(40, origin.population - settlers)
    food_share = min(origin.food * 0.25, settlers * 2.2)
    origin.food = max(0.0, origin.food - food_share)

    new_sid = world.allocate_settlement_id()
    founder = spawn_char_fn(world, "", subrace_id, rng.randint(20, 32), None, new_sid, "FOUNDER", rng)

    inherited = {t for t in sorted(origin.known_techs) if rng.random() < 0.72}
    colony = Settlement(
        id=new_sid,
        name=dest.name,
        population=settlers,
        food=max(140.0, food_share),
        x=dest.x,
        y=dest.y,
        tech_level=1.0,
        ruler_id=founder.id,
        is_danger_zone=dest.is_danger_zone,
        biome=dest.biome,
        region_id=dest.id,
        founded_year=world.year,
        race=spec.race,
        subrace_id=spec.id,
        fortification=0.20 if subrace_id == "half_orc" else 0.12,
        known_techs=inherited,
    )
    recompute_stats_fn(colony)
    fac = create_faction_fn(world, colony, founder, rng)
    rel = get_rel_fn(world, origin.faction_id, fac.id)
    rel.score = friendly_rel

    world.settlements[colony.id] = colony
    dest.discovered = True
    dest.settled_by = colony.id

    emit(
        "HYBRID_SETTLEMENT_FOUNDED",
        8,
        f"HYBRID FOUNDING: {spec.race} settlers from {origin.name} {flavor} at {colony.name} "
        f"({dest.biome.value}), led by {founder.name} of House {founder.house}.",
        [founder.id],
        colony.id,
    )
