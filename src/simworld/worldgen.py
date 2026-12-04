"""Deterministic fantasy continent, name, and dynasty generator."""

from __future__ import annotations

import math
import random

from simworld.models import (
    Biome,
    Character,
    Faction,
    FactionTier,
    GlobalThreat,
    Region,
    Settlement,
    TRAIT_NAMES,
    World,
)

GIVEN_NAMES: tuple[str, ...] = (
    "Aelar", "Baelen", "Caelum", "Daria", "Elowen", "Faelar", "Garrick", "Halia",
    "Ivor", "Jorik", "Kaelen", "Lyra", "Maren", "Nolan", "Orin", "Phaedra",
    "Quillan", "Ronan", "Seraphina", "Talia", "Ulric", "Vael", "Wren", "Xander",
    "Yara", "Zephyr", "Alaric", "Bryn", "Cassian", "Delphine", "Evander", "Freya",
    "Gideon", "Helena", "Isadora", "Jareth", "Kira", "Leander", "Mira", "Nyssa",
    "Oswin", "Rowan", "Soren", "Theron", "Valeria", "Wyatt", "Zara", "Cyrus",
)

HOUSE_PREFIXES: tuple[str, ...] = (
    "Ash", "Storm", "Iron", "Dawn", "Ember", "Frost", "Silver", "Black",
    "Gold", "Dusk", "Star", "Sun", "Moon", "Red", "High", "Deep",
    "Wyrm", "Drake", "Thorn", "Raven", "Stone", "Wave", "Flame", "Oak",
)

HOUSE_SUFFIXES: tuple[str, ...] = (
    "born", "vale", "crest", "watch", "hart", "helm", "spire", "brook",
    "stride", "forge", "ward", "keep", "weaver", "bane", "cloak", "haven",
    "moor", "fang", "wing", "song", "shield", "crown", "wood", "flame",
)

BIOME_PREFIXES: dict[Biome, tuple[str, ...]] = {
    Biome.SAFE_COAST: ("Drift", "Salt", "Tide", "Harbor", "Gull", "Shell", "Cove", "Breaker"),
    Biome.ANCIENT_FOREST: ("Elder", "Moss", "Verdant", "Whisper", "Sylvan", "Briar", "Oaken", "Fern"),
    Biome.MYSTIC_HIGHLANDS: ("Mist", "Aether", "Star", "Cloud", "Rune", "Silver", "Sky", "Glimmer"),
    Biome.SUNKEN_RUINS: ("Sunken", "Lost", "Obsidian", "Hollow", "Relic", "Crumbling", "Mire", "Forgotten"),
    Biome.DRAGON_PEAKS: ("Cinder", "Scorch", "Wyrm", "Ash", "Brimstone", "Scald", "Pyre", "Obsidian"),
}

BIOME_SUFFIXES: dict[Biome, tuple[str, ...]] = {
    Biome.SAFE_COAST: ("landing", "haven", "port", "reach", "bay", "shore"),
    Biome.ANCIENT_FOREST: ("glade", "hold", "wood", "hollow", "grove", "bough"),
    Biome.MYSTIC_HIGHLANDS: ("crag", "spire", "ridge", "tor", "heights", "watch"),
    Biome.SUNKEN_RUINS: ("vault", "sanctum", "citadel", "crypt", "ruin", "arch"),
    Biome.DRAGON_PEAKS: ("peak", "caldera", "roost", "ridge", "maw", "crucible"),
}

BIOME_PROFILES: dict[Biome, tuple[float, float, int]] = {
    # (fertility, relic_richness, base_carrying_capacity)
    Biome.SAFE_COAST: (1.08, 0.65, 1800),
    Biome.ANCIENT_FOREST: (1.30, 0.95, 2600),
    Biome.MYSTIC_HIGHLANDS: (1.00, 1.45, 2000),
    Biome.SUNKEN_RUINS: (0.92, 1.95, 2200),
    Biome.DRAGON_PEAKS: (0.78, 2.30, 1700),
}


def clamp(val: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, val))


def generate_person_name(rng: random.Random) -> str:
    return rng.choice(GIVEN_NAMES)


def generate_house_name(rng: random.Random, existing: set[str]) -> str:
    for _ in range(40):
        candidate = f"{rng.choice(HOUSE_PREFIXES)}{rng.choice(HOUSE_SUFFIXES)}"
        if candidate not in existing:
            return candidate
    return f"{rng.choice(HOUSE_PREFIXES)}{rng.choice(HOUSE_SUFFIXES)}-{len(existing) + 1}"


def generate_region_name(biome: Biome, rng: random.Random, existing: set[str]) -> str:
    prefixes = BIOME_PREFIXES[biome]
    suffixes = BIOME_SUFFIXES[biome]
    for _ in range(40):
        candidate = f"{rng.choice(prefixes)}{rng.choice(suffixes)}"
        if candidate not in existing:
            return candidate
    return f"{rng.choice(prefixes)}{rng.choice(suffixes)} {len(existing) + 1}"


def random_traits(rng: random.Random) -> dict[str, float]:
    return {t: round(clamp(rng.gauss(0.5, 0.22), 0.05, 0.98), 3) for t in TRAIT_NAMES}


def inherit_traits(parent_traits: dict[str, float], rng: random.Random) -> dict[str, float]:
    return {
        t: round(clamp(parent_traits.get(t, 0.5) + rng.gauss(0.0, 0.14), 0.05, 0.98), 3)
        for t in TRAIT_NAMES
    }


def _place_point(
    x_range: tuple[float, float],
    y_range: tuple[float, float],
    placed: list[tuple[float, float]],
    min_dist: float,
    rng: random.Random,
) -> tuple[float, float]:
    best = (rng.uniform(*x_range), rng.uniform(*y_range))
    best_min = -1.0
    for _ in range(30):
        x = round(rng.uniform(*x_range), 1)
        y = round(rng.uniform(*y_range), 1)
        if not placed:
            return (x, y)
        d = min(math.hypot(x - px, y - py) for px, py in placed)
        if d >= min_dist:
            return (x, y)
        if d > best_min:
            best_min = d
            best = (x, y)
    return (round(best[0], 1), round(best[1], 1))


def create_initial_world(seed: int, rng: random.Random) -> World:
    """Create the Year 0 fantasy continent with 100 shipwreck survivors on the western coast."""
    danger_corridor_x = 52.0
    world = World(
        year=0,
        seed=seed,
        danger_corridor_x=danger_corridor_x,
        global_threats=[
            GlobalThreat(
                name="Great Dragon Migration",
                interval_years=60,
                next_trigger_year=60,
                severity=1.0,
                description="Every 60 years, migrating wyrms sweep across the eastern Ash Corridor, burning unprotected settlements.",
            ),
            GlobalThreat(
                name="Ash Winter Blight",
                interval_years=210,
                next_trigger_year=210,
                severity=0.75,
                description="Volcanic ash clouds chill the continent every 210 years, cutting harvests across all biomes.",
            ),
        ],
    )

    placed: list[tuple[float, float]] = []
    used_names: set[str] = set()

    # 1. Starting Coastal Landing Camp
    start_x = round(rng.uniform(10.0, 16.0), 1)
    start_y = round(rng.uniform(42.0, 58.0), 1)
    placed.append((start_x, start_y))
    start_region_name = "Wreckfall Haven"
    used_names.add(start_region_name)

    fert, relics, cap = BIOME_PROFILES[Biome.SAFE_COAST]
    start_region = Region(
        id=world.allocate_region_id(),
        name=start_region_name,
        biome=Biome.SAFE_COAST,
        x=start_x,
        y=start_y,
        is_danger_zone=False,
        fertility=round(fert * rng.uniform(0.95, 1.08), 2),
        relic_richness=round(relics, 2),
        carrying_capacity=cap,
        discovered=True,
        settled_by=None,
    )
    world.regions[start_region.id] = start_region

    # 2. Populate remaining 23 fantasy regions across 5 biomes (West -> East gradient)
    biome_layout: list[tuple[Biome, int, tuple[float, float], tuple[float, float]]] = [
        (Biome.SAFE_COAST, 3, (8.0, 24.0), (10.0, 90.0)),
        (Biome.ANCIENT_FOREST, 5, (24.0, 48.0), (10.0, 90.0)),
        (Biome.MYSTIC_HIGHLANDS, 5, (32.0, 56.0), (8.0, 92.0)),
        (Biome.SUNKEN_RUINS, 5, (53.0, 76.0), (10.0, 90.0)),
        (Biome.DRAGON_PEAKS, 5, (74.0, 94.0), (10.0, 90.0)),
    ]

    for biome, count, x_range, y_range in biome_layout:
        b_fert, b_relics, b_cap = BIOME_PROFILES[biome]
        for _ in range(count):
            rx, ry = _place_point(x_range, y_range, placed, min_dist=11.0, rng=rng)
            placed.append((rx, ry))
            rname = generate_region_name(biome, rng, used_names)
            used_names.add(rname)
            is_danger = rx >= danger_corridor_x or biome in (Biome.SUNKEN_RUINS, Biome.DRAGON_PEAKS)
            region = Region(
                id=world.allocate_region_id(),
                name=rname,
                biome=biome,
                x=rx,
                y=ry,
                is_danger_zone=is_danger,
                fertility=round(b_fert * rng.uniform(0.9, 1.12), 2),
                relic_richness=round(b_relics * rng.uniform(0.9, 1.15), 2),
                carrying_capacity=int(b_cap * rng.uniform(0.88, 1.15)),
                discovered=False,
                settled_by=None,
            )
            world.regions[region.id] = region

    # 3. Create Founding Settlement (100 Shipwreck Survivors) & Founding Dynasty
    existing_houses: set[str] = set()
    founding_house = generate_house_name(rng, existing_houses)
    existing_houses.add(founding_house)
    world.house_founding_years[founding_house] = 1

    settlement_id = world.allocate_settlement_id()
    founder = Character(
        id=world.allocate_character_id(),
        name=generate_person_name(rng),
        house=founding_house,
        age=rng.randint(24, 34),
        parent_id=None,
        alive=True,
        traits=random_traits(rng),
        birth_year=1 - 28,
        settlement_id=settlement_id,
        role="FOUNDER",
        children_count=1,
    )
    founder.birth_year = 1 - founder.age
    world.characters[founder.id] = founder

    # Give the founding captain one young heir so the initial lineage has momentum
    heir_age = rng.randint(4, 11)
    heir = Character(
        id=world.allocate_character_id(),
        name=generate_person_name(rng),
        house=founding_house,
        age=heir_age,
        parent_id=founder.id,
        alive=True,
        traits=inherit_traits(founder.traits, rng),
        birth_year=1 - heir_age,
        settlement_id=settlement_id,
        role="HEIR",
    )
    world.characters[heir.id] = heir

    first_faction_id = world.allocate_faction_id()
    first_faction = Faction(
        id=first_faction_id,
        name=f"Free City of {start_region.name}",
        ruling_house=founding_house,
        capital_settlement_id=settlement_id,
        ruler_id=founder.id,
        ideology=rng.choice(("Flamebound", "Archivist", "Mercantile", "Expansionist", "Traditionalist")),
        founded_year=1,
        tier=FactionTier.CITY_STATE,
        alive=True,
    )
    world.factions[first_faction_id] = first_faction

    first_settlement = Settlement(
        id=settlement_id,
        name=start_region.name,
        population=100,
        food=280.0,
        x=start_region.x,
        y=start_region.y,
        tech_level=1.0,
        ruler_id=founder.id,
        is_danger_zone=start_region.is_danger_zone,
        biome=start_region.biome,
        region_id=start_region.id,
        founded_year=1,
        faction_id=first_faction_id,
        fortification=0.10,
        defense_level=1.45,
    )
    world.settlements[first_settlement.id] = first_settlement
    start_region.settled_by = first_settlement.id

    return world
