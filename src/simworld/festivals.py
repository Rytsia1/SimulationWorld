"""Seasonal Events, Festivals & Living Civic Traditions (Low-Impact Slice-of-Life Worldbuilding)."""

from __future__ import annotations

import random
from typing import Callable

from simworld.models import Biome, Character, Faction, Settlement, World
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]

FESTIVAL_EVENT_TYPES: frozenset[str] = frozenset(
    {
        "HARVEST_FESTIVAL",
        "RELIGIOUS_FESTIVAL",
        "ROYAL_WEDDING",
        "ROYAL_CORONATION",
        "MEMORIAL_DAY",
    }
)

_BIOME_HARVEST_NAMES: dict[Biome, tuple[str, ...]] = {
    Biome.PLAINS: ("Autumn Golden-Sheaf Fair", "First-Reaping Feast", "Sun-Grain Jubilee"),
    Biome.FOREST: ("Moonleaf Harvest", "Silverbark Cider Festival", "Greenbough Gathering"),
    Biome.COASTAL: ("Tide-Bounty Jubilee", "Lantern-Harbor Feast", "Saltwind Catch Fair"),
    Biome.VOLCANIC: ("Cinder-Vine Vintage", "Hearth-Ash Harvest", "Obsidian Wine Feast"),
    Biome.TUNDRA: ("Midwinter Hearth-Feast", "Frost-Hunt Banquet", "Aurora Solstice Fair"),
    Biome.UNDERGROUND: ("Bluecap Glow-Feast", "Deep-Mushroom Harvest", "Cavern Lantern Fair"),
}

_DOMAIN_RELIGIOUS_FESTIVALS: dict[str, tuple[str, str]] = {
    "LIGHT": ("Solstice of Unbroken Dawn", "golden sun-lanterns and dawn hymns"),
    "LIFE": ("Feast of Blooming Renewal", "garland processions and blessings of newborns"),
    "WAR": ("Day of Tempered Blades", "mock tourneys and honor oaths in the square"),
    "KNOWLEDGE": ("Night of Lit Lanterns", "public readings of scrolls and star-watching"),
    "NATURE": ("Rite of the Turning Leaf", "groveside offerings and harvest dances"),
    "DEATH": ("Lanterns of the Pale Ferry", "silent candle floats honoring departed ancestors"),
    "TRICKERY": ("Masquerade of Fools", "masked street plays and riddle contests"),
    "DARKNESS": ("Velvet Eclipse Vigil", "midnight chimes and cloaked candlelight"),
    "FORGE": ("Great Anvil Jubilee", "masterwork exhibitions and ringing hammer-bells"),
    "TEMPEST": ("Gale-Caller's Regatta", "painted sails and storm-warding chants"),
}

_SEASONS: tuple[str, ...] = ("Spring", "Midsummer", "Autumn", "Midwinter")


def _add_civic_tradition(s: Settlement, tradition: str) -> None:
    """Attach a recurring named Civic Tradition to a settlement (capped at 4)."""
    if tradition in s.civic_traditions:
        return
    s.civic_traditions.append(tradition)
    if len(s.civic_traditions) > 4:
        s.civic_traditions.pop(0)


def register_memorial_tradition(world: World, s: Settlement, tragedy_label: str) -> str | None:
    """Turn a real local tragedy or heroic survival into a permanent civic Memorial Day tradition."""
    if not s.alive:
        return None
    clean = tragedy_label.strip()
    if len(clean) > 42:
        clean = clean[:39].rstrip() + "..."
    label = f"Memorial of {clean} (Y{world.year})"
    if not any(t.startswith(f"Memorial of {clean}") for t in s.civic_traditions):
        _add_civic_tradition(s, label)
    return label


def celebrate_royal_wedding(
    world: World,
    fa: Faction,
    fb: Faction,
    emit: EmitFn,
) -> None:
    """Low-impact civic pageantry celebrating a Royal Marriage Alliance between two Noble Houses."""
    cap_a = world.settlements.get(fa.capital_settlement_id)
    cap_b = world.settlements.get(fb.capital_settlement_id)
    if not cap_a or not cap_a.alive:
        return

    feast_name = f"Royal Wedding of House {fa.ruling_house} & House {fb.ruling_house}"
    cap_a.last_festival_name = feast_name
    cap_a.last_festival_year = world.year
    cap_a.trade_unrest = round(max(0.0, cap_a.trade_unrest - 6.0), 1)
    if cap_b and cap_b.alive:
        cap_b.last_festival_name = feast_name
        cap_b.last_festival_year = world.year
        cap_b.trade_unrest = round(max(0.0, cap_b.trade_unrest - 6.0), 1)

    for hname in (fa.ruling_house, fb.ruling_house):
        nh = world.noble_houses.get(hname)
        if nh is not None:
            nh.prestige = round(min(1000.0, nh.prestige + 4.0), 1)

    emit(
        "ROYAL_WEDDING",
        4,
        f"ROYAL WEDDING: Bells rang across {cap_a.name}"
        + (f" and {cap_b.name}" if (cap_b and cap_b.alive) else "")
        + f" as banners of House {fa.ruling_house} and House {fb.ruling_house} were joined in week-long civic feasting.",
        [cid for cid in (fa.ruler_id, fb.ruler_id) if cid],
        cap_a.id,
    )


def celebrate_royal_coronation(
    world: World,
    s: Settlement,
    ruler: Character,
    emit: EmitFn,
    from_regency: bool = False,
) -> None:
    """Low-impact civic Coronation ceremony when an adult ruler ascends in a Town or City."""
    if not s.alive or s.urban_tier not in ("Town", "City"):
        return
    if (world.year - s.last_festival_year) < 8 and not from_regency:
        return

    s.last_festival_name = f"Coronation of {ruler.name}"
    s.last_festival_year = world.year
    s.trade_unrest = round(max(0.0, s.trade_unrest - 4.0), 1)
    nh = world.noble_houses.get(ruler.house)
    if nh is not None:
        nh.prestige = round(min(1000.0, nh.prestige + 4.0), 1)

    occ = "coming-of-age coronation" if from_regency else "coronation pageant"
    emit(
        "ROYAL_CORONATION",
        3,
        f"CORONATION: Citizens of {s.name} ({s.urban_tier}) gathered for the {occ} of {ruler.name} "
        f"of House {ruler.house}, lighting braziers and distributing celebratory bread.",
        [ruler.id],
        s.id,
    )


def _celebrate_harvest_festival(
    world: World,
    s: Settlement,
    rng: random.Random,
    emit: EmitFn,
) -> None:
    pool = _BIOME_HARVEST_NAMES.get(s.biome, ("Autumn Harvest Fair",))
    name = rng.choice(pool)
    season = "Midwinter" if s.biome == Biome.TUNDRA else "Autumn"
    s.last_festival_name = name
    s.last_festival_year = world.year
    s.trade_unrest = round(max(0.0, s.trade_unrest - 6.0), 1)
    if not any(n in s.civic_traditions for n in pool):
        _add_civic_tradition(s, name)

    diaspora_note = (
        f" with {s.minority_race} and {s.race} artisans sharing stalls"
        if s.minority_race and s.minority_race != s.race
        else ""
    )
    emit(
        "HARVEST_FESTIVAL",
        2 if s.urban_tier in ("Hamlet", "Village") else 3,
        f"{season.upper()} HARVEST FESTIVAL: {s.name} ({s.urban_tier}) celebrated the {name} after a "
        f"bountiful yield{diaspora_note}, lifting spirits across the realm.",
        [s.ruler_id] if s.ruler_id else [],
        s.id,
    )


def _celebrate_religious_festival(
    world: World,
    s: Settlement,
    rng: random.Random,
    emit: EmitFn,
) -> None:
    faith_id = s.dominant_faith_id
    if not faith_id or faith_id not in _DOMAIN_RELIGIOUS_FESTIVALS:
        return
    fest_name, flavor = _DOMAIN_RELIGIOUS_FESTIVALS[faith_id]
    deity = world.pantheon.get(faith_id)
    deity_label = deity.name if deity else faith_id.title()
    season = rng.choice(_SEASONS)

    s.last_festival_name = fest_name
    s.last_festival_year = world.year
    s.faith_devotion = round(clamp(s.faith_devotion + 0.03, 0.0, 1.0), 2)
    s.trade_unrest = round(max(0.0, s.trade_unrest - 5.0), 1)
    _add_civic_tradition(s, fest_name)

    venue = "grand temple steps" if "temple" in s.buildings else "town shrine"
    emit(
        "RELIGIOUS_FESTIVAL",
        3,
        f"{season.upper()} HOLY FESTIVAL: Devotees of {deity_label} in {s.name} observed the {fest_name} "
        f"around the {venue} with {flavor}.",
        [s.ruler_id] if s.ruler_id else [],
        s.id,
    )


def _celebrate_memorial_day(
    world: World,
    s: Settlement,
    rng: random.Random,
    emit: EmitFn,
) -> None:
    memorials = [t for t in s.civic_traditions if t.startswith("Memorial of ")]
    if not memorials:
        return
    mem = rng.choice(memorials)
    s.last_festival_name = mem
    s.last_festival_year = world.year
    s.trade_unrest = round(max(0.0, s.trade_unrest - 5.0), 1)

    emit(
        "MEMORIAL_DAY",
        3,
        f"MEMORIAL DAY: {s.name} paused trade for the annual {mem}, lighting vigil candles "
        f"for ancestors who endured the dark years.",
        [s.ruler_id] if s.ruler_id else [],
        s.id,
    )


def update_festivals_5y(
    world: World,
    rng: random.Random,
    emit: EmitFn,
) -> None:
    """Every 5 years: selectively celebrate 1 low-impact Harvest, Religious, or Memorial Day festival."""
    if world.year % 5 != 0:
        return
    living = sorted(world.living_settlements(), key=lambda s: s.id)
    if not living:
        return

    # Curated low-impact cadence (~42% chance per 5y tick -> ~840 peaceful festivals per 10,000y)
    if rng.random() > 0.42:
        return

    eligible = [
        s for s in living
        if s.population >= 80
        and not s.is_apocalyptic_cult
        and (world.year - s.last_festival_year) >= 25
    ]
    if not eligible:
        return

    roll = rng.random()
    # 1. Memorial Day (if any city carries a real historical memorial tradition)
    mem_cities = [s for s in eligible if any(t.startswith("Memorial of ") for t in s.civic_traditions)]
    if mem_cities and roll < 0.30:
        _celebrate_memorial_day(world, rng.choice(mem_cities), rng, emit)
        return

    # 2. Religious Festival (Pantheon-coupled, favoring cities with temples or high devotion)
    rel_cities = [
        s for s in eligible
        if s.dominant_faith_id in _DOMAIN_RELIGIOUS_FESTIVALS
        and ("temple" in s.buildings or s.faith_devotion >= 0.62)
    ]
    if rel_cities and roll < 0.65:
        _celebrate_religious_festival(world, rng.choice(rel_cities), rng, emit)
        return

    # 3. Harvest Festival (food surplus & prosperity)
    harvest_cities = [
        s for s in eligible
        if (s.food / max(s.population, 1)) >= 1.15
    ]
    if harvest_cities:
        _celebrate_harvest_festival(world, rng.choice(harvest_cities), rng, emit)
    elif rel_cities:
        _celebrate_religious_festival(world, rng.choice(rel_cities), rng, emit)
