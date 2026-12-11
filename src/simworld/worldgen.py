"""Deterministic 60x60 biome-map world initializer, multi-race Year 0 setup, and character spawner."""

from __future__ import annotations

import random

from simworld.dnd_classes import assign_dnd_class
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
from simworld.world_map import MapTile, generate_world_map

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
    Biome.COASTAL: ("Drift", "Salt", "Tide", "Harbor", "Gull", "Shell", "Cove", "Breaker"),
    Biome.PLAINS: ("Sun", "Amber", "Gold", "Meadow", "Wind", "Crown", "Green", "High"),
    Biome.FOREST: ("Elder", "Moss", "Verdant", "Whisper", "Sylvan", "Briar", "Oaken", "Fern"),
    Biome.TUNDRA: ("Frost", "Glacier", "Rime", "Winter", "Bleak", "Ice", "Tundra", "Snow"),
    Biome.UNDERGROUND: ("Deep", "Umbra", "Onyx", "Gloom", "Cavern", "Dusk", "Basalt", "Delve"),
    Biome.VOLCANIC: ("Cinder", "Scorch", "Wyrm", "Ash", "Brimstone", "Scald", "Pyre", "Obsidian"),
    Biome.OCEAN: ("Sea", "Wave", "Deep", "Foam"),
}

BIOME_SUFFIXES: dict[Biome, tuple[str, ...]] = {
    Biome.COASTAL: ("haven", "port", "reach", "bay", "shore", "landing"),
    Biome.PLAINS: ("stead", "vale", "field", "watch", "spire", "keep"),
    Biome.FOREST: ("glade", "hold", "wood", "hollow", "grove", "bough"),
    Biome.TUNDRA: ("frost", "drift", "reach", "steppe", "barrens", "watch"),
    Biome.UNDERGROUND: ("delve", "vault", "abyss", "hall", "depths", "chasm"),
    Biome.VOLCANIC: ("peak", "caldera", "roost", "ridge", "maw", "crucible"),
    Biome.OCEAN: ("isle", "reef", "atoll"),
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
    prefixes = BIOME_PREFIXES.get(biome, BIOME_PREFIXES[Biome.PLAINS])
    suffixes = BIOME_SUFFIXES.get(biome, BIOME_SUFFIXES[Biome.PLAINS])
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
    second_parent_id: int | None = None,
    skip_sheet: bool = False,
) -> Character:
    """Create a race-aware Character with full Phase 7 profile, family links, bloodline traits & cultural naming."""
    from simworld.characters import (
        inherit_hereditary_traits,
        link_parent_child,
        min_reproductive_age_for_subrace,
        populate_character_profile,
    )

    # Enforce strict biological parent-child age consistency across all callers
    child_birth_year = max(1, world.year) - age
    if parent_id is not None and parent_id in world.characters:
        pa_chk = world.characters[parent_id]
        if child_birth_year - pa_chk.birth_year < min_reproductive_age_for_subrace(pa_chk.subrace_id):
            parent_id = None
    if second_parent_id is not None and second_parent_id in world.characters:
        pb_chk = world.characters[second_parent_id]
        if child_birth_year - pb_chk.birth_year < min_reproductive_age_for_subrace(pb_chk.subrace_id):
            second_parent_id = None

    spec = get_race_spec(subrace_id)
    # Phase 6 (Step 6.3): Hybrid Cultural Naming — resolve settlement's living Language when present
    lang = None
    if settlement_id is not None and world.languages:
        st = world.settlements.get(settlement_id)
        if st is not None and st.culture_id and st.culture_id in world.cultures:
            lid = world.cultures[st.culture_id].language_id
            if lid and lid in world.languages:
                from simworld.languages import Language

                cand_lang = world.languages[lid]
                if isinstance(cand_lang, Language):
                    lang = cand_lang

    if not house:
        known = existing_houses if existing_houses is not None else set(world.house_founding_years.keys())
        if lang is not None:
            from simworld.languages import generate_house_name as _gen_lang_house

            house = _gen_lang_house(lang, rng, known)
        else:
            house = generate_house_name(rng, known)
        known.add(house)
    world.house_founding_years.setdefault(house, max(1, world.year))

    traits = (
        inherit_traits(parent_traits, rng, subrace_id)
        if parent_traits is not None
        else random_traits(rng, subrace_id)
    )
    dnd_cls = assign_dnd_class(traits, subrace_id, rng)
    start_level = rng.randint(1, 3) if role == "ADVENTURER" else (1 if role == "HEIR" else rng.randint(3, 6))
    if lang is not None:
        from simworld.languages import generate_character_name as _gen_lang_char

        char_name = _gen_lang_char(lang, rng, role=role)
    else:
        char_name = generate_person_name(rng)

    parent_a = world.characters.get(parent_id) if parent_id is not None else None
    parent_b = world.characters.get(second_parent_id) if second_parent_id is not None else None
    house_bt = world.noble_houses[house].bloodline_traits if house in world.noble_houses else ()
    hereditary = inherit_hereditary_traits(
        parent_a,
        parent_b,
        rng,
        house_traits=house_bt,
        is_dragon_bonded=(house in world.dragonbond_houses),
    )

    char = Character(
        id=world.allocate_character_id(),
        name=char_name,
        house=house,
        age=age,
        parent_id=parent_id,
        second_parent_id=second_parent_id,
        alive=True,
        traits=traits,
        birth_year=max(1, world.year) - age,
        race=spec.race,
        subrace_id=spec.id,
        settlement_id=settlement_id,
        role=role,
        dnd_class=dnd_cls,
        level=start_level,
        hereditary_traits=hereditary,
    )
    world.characters[char.id] = char
    if parent_a is not None:
        link_parent_child(parent_a, char, is_second_parent=False)
    if parent_b is not None:
        link_parent_child(parent_b, char, is_second_parent=True)
    if not skip_sheet:
        from simworld.abilities import build_sheet

        build_sheet(world, char)
    populate_character_profile(world, char, rng)
    return char


def create_region_for_tile(
    world: World,
    tile: MapTile,
    rng: random.Random,
    used_names: set[str],
    forced_name: str | None = None,
) -> Region:
    """Create and register a named Region anchored to a specific 60x60 MapTile."""
    name = forced_name if forced_name else generate_region_name(tile.biome, rng, used_names)
    used_names.add(name)
    region = Region(
        id=world.allocate_region_id(),
        name=name,
        biome=tile.biome,
        x=float(tile.x),
        y=float(tile.y),
        is_danger_zone=tile.is_danger_zone,
        fertility=tile.base_food_yield,
        relic_richness=tile.mineral_richness,
        carrying_capacity=tile.carrying_capacity,
        discovered=True,
        settled_by=None,
        buried_techs=set(tile.buried_techs),
        landform=tile.landform.value if hasattr(tile.landform, "value") else str(tile.landform),
        sub_biome=tile.sub_biome,
        elevation=tile.elevation,
        temperature=tile.temperature,
        rainfall=tile.rainfall,
        humidity=tile.humidity,
        has_river=(tile.river_id is not None),
        resources=dict(tile.resources),
        canon_feature_id=tile.canon_feature_id,
    )
    world.regions[region.id] = region
    return region


def build_default_global_threats() -> list[GlobalThreat]:
    """Return the standard continent-wide periodic GlobalThreats."""
    return [
        GlobalThreat(
            name="Great Dragon Migration",
            interval_years=60,
            next_trigger_year=60,
            severity=1.0,
            description="Every 60 years, migrating wyrms sweep across the eastern volcanic corridor, burning unprotected surface settlements.",
        ),
        GlobalThreat(
            name="Continental Plague",
            interval_years=135,
            next_trigger_year=135,
            severity=0.70,
            description="Every 135 years, pestilence strikes dense cities, heavily resisted by Stout Halflings and Hill Dwarves.",
        ),
        GlobalThreat(
            name="Ash Winter Blight",
            interval_years=210,
            next_trigger_year=210,
            severity=0.75,
            description="Volcanic ash clouds chill the continent every 210 years, cutting harvests across all surface biomes.",
        ),
    ]


def populate_initial_enclaves(world: World, rng: random.Random) -> None:
    """Seed the Year-0 multi-race enclaves, founders, heirs, and city-states onto an existing World with world_map."""
    world_map = world.world_map
    assert world_map is not None, "World.world_map must be generated before populating Year-0 enclaves."
    if not world.global_threats:
        world.global_threats = build_default_global_threats()

    used_names: set[str] = set()
    existing_houses: set[str] = set()
    occupied_coords: list[tuple[float, float]] = []

    def seed_enclave(
        tile: MapTile,
        subrace_id: str,
        pop: int,
        start_archive: bool = False,
        forced_name: str | None = None,
    ) -> Settlement:
        spec = get_race_spec(subrace_id)
        region = create_region_for_tile(world, tile, rng, used_names, forced_name=forced_name)
        sid = world.allocate_settlement_id()

        from simworld.characters import link_marriage, min_reproductive_age_for_subrace

        min_rep = min_reproductive_age_for_subrace(subrace_id)
        heir_age = max(4, int(spec.lifespan_min * rng.uniform(0.06, 0.14)))
        founder_age = max(heir_age + min_rep + 2, int(spec.lifespan_min * rng.uniform(0.28, 0.42)))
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
        consort_age = max(heir_age + min_rep + 1, founder_age + rng.randint(-3, 2))
        consort = spawn_character(
            world,
            house="",
            subrace_id=subrace_id,
            age=consort_age,
            parent_id=None,
            settlement_id=sid,
            role="CONSORT",
            rng=rng,
            existing_houses=existing_houses,
        )
        link_marriage(world, founder, consort)
        spawn_character(
            world,
            house=founder.house,
            subrace_id=subrace_id,
            age=heir_age,
            parent_id=founder.id,
            second_parent_id=consort.id,
            settlement_id=sid,
            role="HEIR",
            rng=rng,
            parent_traits=founder.traits,
            existing_houses=existing_houses,
        )
        founder.children_count = 1
        consort.children_count = 1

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

        base_fort = 0.28 if spec.has_trait("fortress_mastery") else (0.18 if tile.is_danger_zone else 0.10)
        base_def = tile.base_defense + base_fort * 4.5 + (2.2 if spec.has_trait("fortress_mastery") else 0.0)
        if spec.has_trait("forest_defense") and tile.biome == Biome.FOREST:
            base_def += 2.5

        from simworld.civilizations import score_settlement_tile

        ps = score_settlement_tile(world_map, tile, spec.id, existing_coords=occupied_coords)
        settlement = Settlement(
            id=sid,
            name=region.name,
            population=pop,
            food=float(pop) * 2.8,
            x=float(tile.x),
            y=float(tile.y),
            tech_level=1.0,
            ruler_id=founder.id,
            is_danger_zone=tile.is_danger_zone,
            biome=tile.biome,
            region_id=region.id,
            founded_year=1,
            faction_id=fid,
            race=spec.race,
            subrace_id=spec.id,
            fortification=base_fort,
            defense_level=round(min(10.0, base_def), 2),
            has_archive=start_archive,
            archive_level=1 if start_archive else 0,
            placement_scores=ps.to_dict(),
        )
        world.settlements[sid] = settlement
        region.settled_by = sid
        occupied_coords.append((float(tile.x), float(tile.y)))
        return settlement

    sx = world_map.width / 60.0
    sy = world_map.height / 60.0
    secondary_ids = [c.id for c in world_map.continents if c.id != 1 and not c.is_islet]

    def overseas_anchor(east: bool) -> tuple[float, float, set[int] | None]:
        """Centroid of the easternmost (dragon lands) or westernmost secondary continent, if any exist."""
        conts = [world_map.continent_by_id(i) for i in secondary_ids]
        conts = [c for c in conts if c is not None]
        if not conts:
            return 0.0, 0.0, None
        cont = max(conts, key=lambda c: (c.centroid_x, -c.id)) if east else min(conts, key=lambda c: (c.centroid_x, c.id))
        return cont.centroid_x, cont.centroid_y, {cont.id}

    def pick_start_tile(
        subrace_id: str,
        anchor_x: float,
        anchor_y: float,
        prefer_safe: bool = False,
        continents: set[int] | None = None,
    ) -> MapTile:
        for md, safe in ((7.0, prefer_safe), (3.0, False)):
            tile = world_map.find_best_expansion_tile(
                origin_x=anchor_x,
                origin_y=anchor_y,
                subrace_id=subrace_id,
                occupied_coords=occupied_coords,
                rng=rng,
                min_dist=md,
                prefer_safe=safe,
                allowed_continents=continents,
            )
            if tile is not None:
                return tile
        # Last resort: drop the continent restriction rather than failing worldgen
        tile = world_map.find_best_expansion_tile(
            origin_x=anchor_x,
            origin_y=anchor_y,
            subrace_id=subrace_id,
            occupied_coords=occupied_coords,
            rng=rng,
            min_dist=3.0,
        )
        assert tile is not None
        return tile

    home = {1}  # The Shattered Continent

    # (a) 100 Outsider Humans cast into a western COASTAL tile (anchored to canon geo:riftfall_shore if pinned)
    rift_pin = next(
        (p for p in getattr(world_map, "canon_pins", ()) if getattr(p, "id", None) == "geo:riftfall_shore"),
        None,
    )
    if rift_pin is not None:
        human_tile = world_map.tile_at(rift_pin.x, rift_pin.y)
        if not human_tile.habitable:
            human_tile = pick_start_tile(
                "human", anchor_x=float(rift_pin.x), anchor_y=float(rift_pin.y), prefer_safe=True, continents=home
            )
    else:
        human_tile = pick_start_tile("human", anchor_x=8.0 * sx, anchor_y=30.0 * sy, prefer_safe=True, continents=home)
    seed_enclave(human_tile, "human", pop=100, start_archive=False, forced_name="Riftfall Haven")

    # (b) Native Elf Enclaves: High Elf, Wood Elf, Dark Elf (home continent)
    seed_enclave(pick_start_tile("high_elf", 26.0 * sx, 26.0 * sy, prefer_safe=True, continents=home), "high_elf", pop=120, start_archive=True)
    seed_enclave(pick_start_tile("wood_elf", 20.0 * sx, 34.0 * sy, prefer_safe=True, continents=home), "wood_elf", pop=120, start_archive=False)
    seed_enclave(pick_start_tile("dark_elf", 32.0 * sx, 28.0 * sy, prefer_safe=False, continents=home), "dark_elf", pop=120, start_archive=False)

    # (c) Native Dwarf Stronghold (Mountain or Hill Dwarf)
    dwarf_sub = rng.choice(("mountain_dwarf", "hill_dwarf"))
    seed_enclave(pick_start_tile(dwarf_sub, 36.0 * sx, 24.0 * sy, prefer_safe=False, continents=home), dwarf_sub, pop=130, start_archive=True)

    # (d) Native Dragonborn Clans: 1 Chromatic (home continent's dragon corridor) + 1 Metallic (overseas)
    chrom_id = rng.choice(CHROMATIC_DRAGONBORN_IDS)
    metal_id = rng.choice(METALLIC_DRAGONBORN_IDS)
    seed_enclave(pick_start_tile(chrom_id, 46.0 * sx, 30.0 * sy, prefer_safe=False, continents=home), chrom_id, pop=115, start_archive=False)
    mx, my, mcont = overseas_anchor(east=True)
    if mcont is None:  # single-landmass map: keep the canonical home-continent anchor
        mx, my, mcont = 44.0 * sx, 16.0 * sy, home
    seed_enclave(pick_start_tile(metal_id, mx, my, prefer_safe=False, continents=mcont), metal_id, pop=115, start_archive=False)

    # (e) Native Halfling Shire (Lightfoot or Stout Halfling), overseas when a second continent exists
    half_sub = rng.choice(("lightfoot_halfling", "stout_halfling"))
    hx, hy, hcont = overseas_anchor(east=False)
    if hcont is None:
        hx, hy, hcont = 16.0 * sx, 42.0 * sy, home
    seed_enclave(pick_start_tile(half_sub, hx, hy, prefer_safe=True, continents=hcont), half_sub, pop=115, start_archive=False)


def create_initial_world(seed: int, rng: random.Random, *, world_map: object | None = None) -> World:
    """
    Create the Year 0 deterministic 60x60 biome continent:
    100 Outsider Humans cast into a western COASTAL tile of a world already inhabited by
    native Elves (High, Wood, Dark), Dwarves (Hill/Mountain), Dragonborn (Chromatic & Metallic),
    and Halflings (Lightfoot/Stout). Strictly ZERO Half-Elves or Half-Orcs exist at Year 0.
    """
    wm = world_map if world_map is not None else generate_world_map(seed=seed, width=60, height=60)  # multi-continent
    world = World(
        year=1,
        seed=seed,
        danger_corridor_x=wm.danger_corridor_x,
        map_width=wm.width,
        map_height=wm.height,
        world_map=wm,
        global_threats=build_default_global_threats(),
    )
    populate_initial_enclaves(world, rng)
    return world
