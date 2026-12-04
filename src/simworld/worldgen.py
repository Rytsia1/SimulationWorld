"""Deterministic 8-biome fantasy continent, multi-race Year 0 setup, and character spawner."""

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
from simworld.races import (
    CHROMATIC_DRAGONBORN_IDS,
    METALLIC_DRAGONBORN_IDS,
    apply_race_trait_biases,
    get_race_spec,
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
    Biome.FROZEN_TUNDRA: ("Frost", "Glacier", "Rime", "Winter", "Bleak", "Ice", "Tundra", "Snow"),
    Biome.MIRE_SWAMP: ("Mire", "Fen", "Bog", "Murk", "Silt", "Reed", "Venom", "Marsh"),
    Biome.UNDERDARK_CAVERNS: ("Deep", "Umbra", "Onyx", "Gloom", "Cavern", "Dusk", "Basalt", "Delve"),
    Biome.SUNKEN_RUINS: ("Sunken", "Lost", "Obsidian", "Hollow", "Relic", "Crumbling", "Mire", "Forgotten"),
    Biome.DRAGON_PEAKS: ("Cinder", "Scorch", "Wyrm", "Ash", "Brimstone", "Scald", "Pyre", "Obsidian"),
}

BIOME_SUFFIXES: dict[Biome, tuple[str, ...]] = {
    Biome.SAFE_COAST: ("landing", "haven", "port", "reach", "bay", "shore"),
    Biome.ANCIENT_FOREST: ("glade", "hold", "wood", "hollow", "grove", "bough"),
    Biome.MYSTIC_HIGHLANDS: ("crag", "spire", "ridge", "tor", "heights", "watch"),
    Biome.FROZEN_TUNDRA: ("frost", "drift", "reach", "steppe", "barrens", "watch"),
    Biome.MIRE_SWAMP: ("fen", "mire", "marsh", "bog", "sink", "hollow"),
    Biome.UNDERDARK_CAVERNS: ("delve", "vault", "abyss", "hall", "depths", "chasm"),
    Biome.SUNKEN_RUINS: ("vault", "sanctum", "citadel", "crypt", "ruin", "arch"),
    Biome.DRAGON_PEAKS: ("peak", "caldera", "roost", "ridge", "maw", "crucible"),
}

BIOME_PROFILES: dict[Biome, tuple[float, float, int]] = {
    # (fertility, relic_richness, base_carrying_capacity)
    Biome.SAFE_COAST: (1.12, 0.65, 2000),
    Biome.ANCIENT_FOREST: (1.30, 0.95, 2500),
    Biome.MYSTIC_HIGHLANDS: (1.02, 1.50, 2100),
    Biome.FROZEN_TUNDRA: (0.84, 1.15, 1650),
    Biome.MIRE_SWAMP: (0.96, 1.20, 1750),
    Biome.UNDERDARK_CAVERNS: (0.86, 1.65, 1950),
    Biome.SUNKEN_RUINS: (0.92, 1.95, 2100),
    Biome.DRAGON_PEAKS: (0.80, 2.30, 1750),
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


def random_traits(rng: random.Random, subrace_id: str = "human") -> dict[str, float]:
    raw = {t: clamp(rng.gauss(0.5, 0.20), 0.05, 0.98) for t in TRAIT_NAMES}
    return apply_race_trait_biases(raw, subrace_id)


def inherit_traits(
    parent_traits: dict[str, float],
    rng: random.Random,
    subrace_id: str = "human",
) -> dict[str, float]:
    spec = get_race_spec(subrace_id)
    out: dict[str, float] = {}
    for t in TRAIT_NAMES:
        # Gentle regression toward race bias + heritable parent variance
        bias_pull = spec.trait_biases.get(t, 0.0) * 0.22
        val = parent_traits.get(t, 0.5) + bias_pull + rng.gauss(0.0, 0.13)
        out[t] = round(clamp(val, 0.05, 0.98), 3)
    return out


def spawn_character(
    world: World,
    house: str,
    subrace_id: str,
    age: int,
    parent_id: int | None,
    settlement_id: int | None,
    role: str,
    rng: random.Random,
    parent_traits: dict[str, float] | None = None,
    existing_houses: set[str] | None = None,
) -> Character:
    """Create a race-aware Character applying race trait_biases and registering its House."""
    spec = get_race_spec(subrace_id)
    if not house:
        known = existing_houses if existing_houses is not None else set(world.house_founding_years.keys())
        house = generate_house_name(rng, known)
        known.add(house)
    world.house_founding_years.setdefault(house, max(1, world.year))

    traits = (
        inherit_traits(parent_traits, rng, subrace_id)
        if parent_traits is not None
        else random_traits(rng, subrace_id)
    )
    char = Character(
        id=world.allocate_character_id(),
        name=generate_person_name(rng),
        house=house,
        age=age,
        parent_id=parent_id,
        alive=True,
        traits=traits,
        birth_year=max(1, world.year) - age,
        race=spec.race,
        subrace_id=spec.id,
        settlement_id=settlement_id,
        role=role,
    )
    world.characters[char.id] = char
    return char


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
    """
    Create the Year 0 8-biome fantasy continent:
    100 Outsider Humans cast into the western shore of a world already inhabited by native
    Elves (High, Wood, Dark), Dwarves (Hill/Mountain), Dragonborn (Chromatic & Metallic),
    and Halflings (Lightfoot/Stout). Strictly ZERO Half-Elves or Half-Orcs exist at Year 0.
    """
    danger_corridor_x = 54.0
    world = World(
        year=1,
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
                name="Continental Plague",
                interval_years=135,
                next_trigger_year=135,
                severity=0.70,
                description="Every 135 years, pestilence strikes dense urban centers, heavily resisted by Stout Halflings and Hill Dwarves.",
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

    # 1. Human Outsider Arrival Site (Western Shore)
    start_x = round(rng.uniform(10.0, 16.0), 1)
    start_y = round(rng.uniform(42.0, 56.0), 1)
    placed.append((start_x, start_y))
    start_region_name = "Riftfall Haven"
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

    # 2. Populate remaining 27 regions across all 8 fantasy biomes
    biome_layout: list[tuple[Biome, int, tuple[float, float], tuple[float, float]]] = [
        (Biome.SAFE_COAST, 3, (8.0, 23.0), (10.0, 90.0)),
        (Biome.ANCIENT_FOREST, 4, (22.0, 44.0), (20.0, 82.0)),
        (Biome.FROZEN_TUNDRA, 3, (22.0, 68.0), (6.0, 20.0)),
        (Biome.MIRE_SWAMP, 3, (22.0, 66.0), (78.0, 94.0)),
        (Biome.MYSTIC_HIGHLANDS, 4, (32.0, 52.0), (22.0, 78.0)),
        (Biome.UNDERDARK_CAVERNS, 3, (46.0, 74.0), (20.0, 80.0)),
        (Biome.SUNKEN_RUINS, 3, (56.0, 78.0), (22.0, 78.0)),
        (Biome.DRAGON_PEAKS, 4, (76.0, 94.0), (14.0, 88.0)),
    ]

    for biome, count, x_range, y_range in biome_layout:
        b_fert, b_relics, b_cap = BIOME_PROFILES[biome]
        for _ in range(count):
            rx, ry = _place_point(x_range, y_range, placed, min_dist=9.5, rng=rng)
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
                fertility=round(b_fert * rng.uniform(0.90, 1.12), 2),
                relic_richness=round(b_relics * rng.uniform(0.90, 1.15), 2),
                carrying_capacity=int(b_cap * rng.uniform(0.88, 1.15)),
                discovered=False,
                settled_by=None,
            )
            world.regions[region.id] = region

    # 3. Seed Starting Multi-Race Settlements (5 Base Races; NO Half-Elf / Half-Orc at Year 0!)
    existing_houses: set[str] = set()

    def seed_enclave(region: Region, subrace_id: str, pop: int, start_archive: bool = False) -> Settlement:
        spec = get_race_spec(subrace_id)
        sid = world.allocate_settlement_id()
        # Scale starting founder age proportionally to species lifespan
        founder_age = max(22, int(spec.lifespan_min * rng.uniform(0.28, 0.42)))
        founder = spawn_character(
            world,
            house="",
            subrace_id=subrace_id,
            age=founder_age,
            parent_id=None,
            settlement_id=sid,
            role="FOUNDER",
            rng=rng,
            existing_houses=existing_houses,
        )
        # Give each founding leader one heir scaled to species youth
        heir_age = max(4, int(spec.lifespan_min * rng.uniform(0.06, 0.14)))
        spawn_character(
            world,
            house=founder.house,
            subrace_id=subrace_id,
            age=heir_age,
            parent_id=founder.id,
            settlement_id=sid,
            role="HEIR",
            rng=rng,
            parent_traits=founder.traits,
            existing_houses=existing_houses,
        )
        founder.children_count = 1

        fid = world.allocate_faction_id()
        faction = Faction(
            id=fid,
            name=f"Free City of {region.name}",
            ruling_house=founder.house,
            capital_settlement_id=sid,
            ruler_id=founder.id,
            ideology=spec.ideology_bias,
            founded_year=1,
            race=spec.race,
            subrace_id=spec.id,
            tier=FactionTier.CITY_STATE,
            alive=True,
        )
        world.factions[fid] = faction

        base_fort = 0.28 if spec.has_trait("fortress_mastery") else (0.18 if region.is_danger_zone else 0.10)
        base_def = 1.0 + base_fort * 4.5 + (2.2 if spec.has_trait("fortress_mastery") else 0.0)
        if spec.has_trait("forest_defense") and region.biome == Biome.ANCIENT_FOREST:
            base_def += 2.5

        settlement = Settlement(
            id=sid,
            name=region.name,
            population=pop,
            food=float(pop) * 2.8,
            x=region.x,
            y=region.y,
            tech_level=1.0,
            ruler_id=founder.id,
            is_danger_zone=region.is_danger_zone,
            biome=region.biome,
            region_id=region.id,
            founded_year=1,
            faction_id=fid,
            race=spec.race,
            subrace_id=spec.id,
            fortification=base_fort,
            defense_level=round(min(10.0, base_def), 2),
            has_archive=start_archive,
            archive_level=1 if start_archive else 0,
        )
        world.settlements[sid] = settlement
        region.discovered = True
        region.settled_by = sid
        return settlement

    def pick_unsettled_region(preferred_biomes: tuple[str, ...]) -> Region:
        unsettled = [r for r in world.regions.values() if r.settled_by is None]
        for bname in preferred_biomes:
            matches = [r for r in unsettled if r.biome.value == bname]
            if matches:
                return matches[0]
        return unsettled[0]

    # (a) 100 Outsider Humans cast into Riftfall Haven
    seed_enclave(start_region, "human", pop=100, start_archive=False)

    # (b) Native Elf Enclaves: High Elf, Wood Elf, Dark Elf
    seed_enclave(pick_unsettled_region(("Mystic Highlands", "Sunken Ruins")), "high_elf", pop=120, start_archive=True)
    seed_enclave(pick_unsettled_region(("Ancient Forest",)), "wood_elf", pop=120, start_archive=False)
    seed_enclave(pick_unsettled_region(("Underdark Caverns", "Sunken Ruins")), "dark_elf", pop=120, start_archive=False)

    # (c) Native Dwarf Stronghold (Hill or Mountain Dwarf)
    dwarf_sub = rng.choice(("mountain_dwarf", "hill_dwarf"))
    seed_enclave(pick_unsettled_region(get_race_spec(dwarf_sub).preferred_biomes), dwarf_sub, pop=130, start_archive=True)

    # (d) Native Dragonborn Clans: 1 Chromatic + 1 Metallic (drawn from the 10 elemental lineages)
    chrom_id = rng.choice(CHROMATIC_DRAGONBORN_IDS)
    metal_id = rng.choice(METALLIC_DRAGONBORN_IDS)
    seed_enclave(pick_unsettled_region(get_race_spec(chrom_id).preferred_biomes), chrom_id, pop=115, start_archive=False)
    seed_enclave(pick_unsettled_region(get_race_spec(metal_id).preferred_biomes), metal_id, pop=115, start_archive=False)

    # (e) Native Halfling Shire (Lightfoot or Stout Halfling)
    half_sub = rng.choice(("lightfoot_halfling", "stout_halfling"))
    seed_enclave(pick_unsettled_region(get_race_spec(half_sub).preferred_biomes), half_sub, pop=115, start_archive=False)

    return world
